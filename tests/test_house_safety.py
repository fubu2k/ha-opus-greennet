"""What the house dashboard never does by itself, and never claims."""

from __future__ import annotations

from typing import Any

import pytest

from .house_page import run_house

ACT = """
    page._selected = "THING";
    const state = Object.values(page._hass.states)[0];
"""
BUTTONS = """
    const buttons = () => page._controls("THING", state).filter(Boolean)
      .flatMap((node) => node.all()).filter((node) => node.localName === "button");
    const named = () => buttons().map((node) => node.textContent);
    const press = (name) => buttons().find((node) =>
      node.textContent.includes(name)).click();
"""


@pytest.mark.parametrize("locked", [True, False])
def test_an_output_of_an_alarm_system_is_never_switched(locked: bool) -> None:
    """Whatever asks for it: a button, a slider or a row of lamps."""
    sent = run_house(
        {"switch.a": ("off", {})},
        {"thing": ["switch.a"]},
        f"{ACT} await page._act(state, 'turn_on'); return sent;",
        locked=["switch.a"] if locked else [],
    )
    assert sent == (
        [] if locked else [["switch", "turn_on", {}, {"entity_id": "switch.a"}, False]]
    )


def test_the_command_itself_knows_the_alarm_system() -> None:
    """Also if a list of what can be switched ever forgets to leave it out."""
    sent = run_house(
        {"switch.a": ("off", {})},
        {"thing": ["switch.a"]},
        f"""{ACT} page._switchable = () => [state];
            await page._act(state, 'turn_on');
            return sent;
        """,
        locked=["switch.a"],
    )
    assert sent == []


def test_a_group_with_an_output_of_an_alarm_system_is_never_switched() -> None:
    sent = run_house(
        {
            "light.group": ("off", {"entity_id": ["light.inner"]}),
            "light.inner": ("off", {"entity_id": ["light.hall", "switch.siren"]}),
            "light.hall": ("off", {}),
            "switch.siren": ("off", {}),
        },
        {"thing": ["light.group"]},
        f"{ACT} await page._act(state, 'turn_on'); return sent;",
        locked=["switch.siren"],
    )
    assert sent == []


@pytest.mark.parametrize(
    ("entity", "about", "value", "button", "action"),
    [
        ("cover.a", {"device_class": "garage"}, "closed", "Open", "open_cover"),
        ("cover.a", {"device_class": "gate"}, "open", "Close", "close_cover"),
        ("lock.a", {}, "locked", "Unlock", "unlock"),
    ],
)
def test_a_garage_a_gate_and_a_lock_ask_first(
    entity: str, about: dict[str, Any], value: str, button: str, action: str
) -> None:
    """The first tap only asks, and only a yes sends the command."""
    first, asked, after_no, sent = run_house(
        {entity: (value, about)},
        {"thing": [entity]},
        f"""{ACT} {BUTTONS}
            const first = [named(), sent.length];
            press({button!r});
            const asked = [named(), sent.length];
            press("No");
            const afterNo = [named(), sent.length];
            press({button!r});
            press("Yes");
            return [first, asked, afterNo, sent];
        """,
    )
    assert any(button in name for name in first[0])
    assert not any("Yes" in name for name in first[0])
    assert any("Yes" in name for name in asked[0])
    assert after_no == first
    assert (first[1], asked[1]) == (0, 0)
    assert [(call[1], call[3]) for call in sent] == [(action, {"entity_id": entity})]


@pytest.mark.parametrize(
    ("states", "entities"),
    [
        ({"binary_sensor.a": ("unknown", {"device_class": "window"})}, None),
        ({"binary_sensor.a": ("unavailable", {"device_class": "door"})}, None),
        ({"lock.a": ("unknown", {})}, None),
        ({}, ["binary_sensor.a"]),
    ],
)
def test_a_window_or_door_nobody_knows_is_not_shut(
    states: dict[str, Any], entities: list[str] | None
) -> None:
    told, check = run_house(
        states,
        {"thing": entities or list(states)},
        "return [page._stateOf('wing', Object.keys(page._floor.places)"
        ".map((id) => [id, page._liveOf(id)])), check()];",
        symbols=None if states else {"thing": "contact"},
    )
    assert told != "all closed"
    assert "Everything is shut" not in check
    assert "thing" in check.split("Not known", 1)[1]


@pytest.mark.parametrize("gone", ["connection", "page"])
def test_nothing_is_all_right_without_home_assistant(gone: str) -> None:
    """The last states stay on the page, but nobody knows whether they still hold."""
    script = (
        "page._lost = true; return check();" if gone == "page" else "return check();"
    )
    states = {"light.a": ("off", {})}
    assert "All lights are off" in run_house(
        states, {"a": ["light.a"]}, "return check();"
    )
    check = run_house(
        states, {"a": ["light.a"]}, script, connected=gone != "connection"
    )
    assert "lights are off" not in check
    assert "Everything is shut" not in check
