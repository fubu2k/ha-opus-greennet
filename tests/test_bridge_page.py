"""The page in the sidebar and its tabs."""

from __future__ import annotations

import json
import re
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
    Tab,
    async_setup_bridge_page,
)
from custom_components.opus_greennet.config_backup import PANEL_FILE as BACKUP_FILE
from custom_components.opus_greennet.floor_plan import PANEL_FILE as PLAN_FILE
from custom_components.opus_greennet.link_plan import PANEL_FILE as LINKS_FILE
from custom_components.opus_greennet.start_page import PANEL_FILE as START_FILE
from custom_components.opus_greennet.system_check import PANEL_FILE as CHECK_FILE
from custom_components.opus_greennet.without_ha import PANEL_FILE as WITHOUT_FILE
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
        ("start", "Start", "Start"),
        ("devices", "Devices", "Geräte"),
        ("links", "Who controls what", "Wer schaltet was"),
        ("without-ha", "Without Home Assistant", "Ohne Home Assistant"),
        ("floor-plan", "Floor plan", "Grundriss"),
        ("backup", "Backup", "Sicherung"),
        ("support", "Support package", "Supportpaket"),
        ("repeater-trial", "Test a repeater", "Repeater testen"),
    ]
    # Those without an entry in the row of tabs are reached from other pages.
    assert [tab["path"] for tab in config["tabs"] if not tab["nav"]] == [
        "without-ha",
        "floor-plan",
        "support",
        "repeater-trial",
    ]
    # The travel times are known, but not shown: this gateway has no blind.
    assert "blind-times" in [tab.path for tab in hass.data[DATA_TABS]]

    # Setting up once more changes nothing.
    await async_setup_bridge_page(hass)
    assert len(hass.data[DATA_TABS]) == 9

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
        "async_setup_start_page",
        "async_setup_backup_page",
        "async_setup_system_check",
        "async_setup_link_plan",
        "async_setup_without_ha",
        "async_setup_floor_plan",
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


@pytest.mark.parametrize(
    "file", [START_FILE, BACKUP_FILE, CHECK_FILE, LINKS_FILE, PLAN_FILE]
)
def test_every_tab_has_a_place_for_the_tabs(file: Any) -> None:
    assert 'el("slot", { name: "tabs" })' in file.read_text(encoding="utf-8")


def test_a_task_has_the_arrow_back_in_place_of_the_tabs() -> None:
    """A task is left the same way everywhere: by the arrow in its header."""
    page = WITHOUT_FILE.read_text(encoding="utf-8")
    assert 'className: "back"' in page
    assert "this._leave()" in page
    assert 'name: "tabs"' not in page
    assert "ha-menu-button" not in page


@pytest.mark.parametrize("file", [PANEL_FILE, START_FILE, WITHOUT_FILE, PLAN_FILE])
def test_the_frame_and_the_start_never_write_html(file: Any) -> None:
    page = file.read_text(encoding="utf-8")
    for unsafe in ("innerHTML", "outerHTML", "insertAdjacentHTML", "eval("):
        assert unsafe not in page


def test_a_tab_without_an_entry_names_the_one_to_mark() -> None:
    """The travel times are reached through links and belong to the devices."""
    tab = Tab(
        "blind-times",
        "x-panel",
        "/x.js",
        "Blinds",
        "Jalousien",
        nav=False,
        parent="devices",
    )
    assert tab.as_config() == {
        "path": "blind-times",
        "element": "x-panel",
        "module_url": "/x.js",
        "english": "Blinds",
        "german": "Jalousien",
        "nav": False,
        "parent": "devices",
    }
    assert Tab("start", "y-panel", "/y.js", "Start", "Start").as_config()["nav"]


@pytest.mark.parametrize(
    "file", [START_FILE, WITHOUT_FILE, PLAN_FILE.with_name("opus-plan-tools.js")]
)
def test_a_page_says_everything_in_both_languages(file: Any) -> None:
    """Both tables of texts have the same keys and the same placeholders."""
    import json

    page = file.read_text(encoding="utf-8")
    start = page.index("const TEXTS = ")
    end = page.index("\n};\n", start)
    body = page[start + len("const TEXTS = ") : end] + "}"
    # The table is written as JavaScript: quote its keys and drop trailing commas.
    body = re.sub(r"([{,]\s*)([A-Za-z_]\w*):", r'\1"\2":', body)
    body = re.sub(r",(\s*[}\]])", r"\1", body)
    texts = json.loads(body)

    def flat(value: Any, path: str = "") -> dict[str, str]:
        if isinstance(value, str):
            return {path: value}
        items = value.items() if isinstance(value, dict) else enumerate(value)
        return {
            k: v for key, item in items for k, v in flat(item, f"{path}/{key}").items()
        }

    english, german = flat(texts["en"]), flat(texts["de"])
    assert english.keys() == german.keys()
    for key, text in english.items():
        assert sorted(re.findall(r"\{\w+\}", text)) == sorted(
            re.findall(r"\{\w+\}", german[key])
        ), key


def test_the_start_page_keeps_few_tasks_in_sight() -> None:
    """A new task goes into a group of the fold, not next to the six."""
    page = START_FILE.read_text(encoding="utf-8")
    tasks = page[page.index("  _tasks() {") :]
    tasks = tasks[: tasks.index("\n  }\n")]
    main, groups = tasks.split("const groups = [", 1)
    assert len(re.findall(r'^\s+\["mdi:', main, re.MULTILINE)) == 6
    # Each task is offered once, and each one has its texts in the table.
    used = re.findall(r'\["mdi:[\w-]+", texts\.(\w+),', tasks)
    assert len(used) == len(set(used))
    table = page[page.index("const TEXTS = ") : page.index("const STYLE")]
    known = set(re.findall(r"^      (\w+): \[", table, re.MULTILINE))
    # What another part of the page adds later may still be missing here.
    later = {"link", "without", "repeater", "plan"}
    assert set(used) - later <= known
    assert len(re.findall(r"\[texts\.group_\w+, shown\(", groups)) == 3


@pytest.mark.parametrize(
    ("language", "fold", "tasks"),
    [
        ("en", "More tasks", ("Calibrate a blind", "Test a repeater")),
        ("de", "Weitere Aufgaben", ("Jalousie einmessen", "Repeater testen")),
    ],
)
def test_a_repair_names_the_fold_its_task_is_in(
    language: str, fold: str, tasks: tuple[str, ...]
) -> None:
    """Whoever follows a repair to a folded task has to find it."""
    path = PANEL_FILE.parents[2] / "translations" / f"{language}.json"
    issues = json.loads(path.read_text(encoding="utf-8"))["issues"]
    texts = [str(issue) for issue in issues.values()]
    for task in tasks:
        naming = [text for text in texts if f"**{task}**" in text]
        assert naming
        assert all(f"**{fold}**" in text for text in naming)


def test_the_list_and_the_floor_plan_take_the_same_contacts_for_doors() -> None:
    rules = [
        re.findall(r"^const DOOR = .+$", file.read_text(encoding="utf-8"), re.MULTILINE)
        for file in (CHECK_FILE, PLAN_FILE.with_name("opus-plan-tools.js"))
    ]
    assert len(rules[0]) == 1
    assert rules[0] == rules[1]


def test_a_backup_that_can_be_undone_has_room_for_its_name_on_a_phone() -> None:
    """Its button goes below the name and not beside it."""
    folder = BACKUP_FILE.parent
    view = (folder / "opus-backup-view.js").read_text(encoding="utf-8")
    assert '`item${backup.safety ? " safety" : ""}`' in view
    style = (folder / "opus-backup-style.js").read_text(encoding="utf-8")
    phone = style.split("@media (max-width: 600px) {")[1].split("\n  }\n")[0]
    assert ".item.safety { flex-wrap: wrap;" in phone
    assert ".item.safety .open { flex-basis: 100%; }" in phone
