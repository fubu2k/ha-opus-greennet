"""What the house dashboard says, above all while something is not known."""

from __future__ import annotations

from typing import Any

import pytest

from .house_page import run_house

LAMP = ("off", {})
SMOKE = {"device_class": "smoke"}
WINDOW = {"device_class": "window"}
TELL = "return [told('light'), told('safety'), told('wing'), check()];"


def test_all_is_well_only_when_everything_has_reported() -> None:
    """The one case in which the page says that everything is shut and off."""
    lights, safety, windows, check = run_house(
        {
            "light.a": LAMP,
            "binary_sensor.smoke": ("off", SMOKE),
            "binary_sensor.window": ("off", WINDOW),
        },
        {
            "lamp": ["light.a"],
            "smoke": ["binary_sensor.smoke"],
            "window": ["binary_sensor.window"],
        },
        TELL,
        symbols={"lamp": "light", "smoke": "smoke", "window": "contact"},
    )
    assert (lights, safety, windows) == ("off", "no alarm", "all closed")
    assert "Everything is shut, all lights are off" in check
    assert "Not known" not in check


@pytest.mark.parametrize("silent", ["unknown", "unavailable"])
@pytest.mark.parametrize("own", [True, False])
def test_silence_is_never_told_as_off_shut_or_quiet(silent: str, own: bool) -> None:
    """After a restart many a device has not reported yet."""
    symbols = {"lamp": "light", "smoke": "smoke", "window": "contact"}
    lights, safety, windows, check = run_house(
        {
            "light.a": (silent, {}),
            "light.b": LAMP,
            "binary_sensor.smoke": (silent, SMOKE),
            "binary_sensor.smoke_b": ("off", SMOKE),
            "binary_sensor.window": (silent, WINDOW),
            "binary_sensor.window_b": ("off", WINDOW),
        },
        {
            "lamp": ["light.a"],
            "lamp b": ["light.b"],
            "smoke": ["binary_sensor.smoke"],
            "smoke b": ["binary_sensor.smoke_b"],
            "window": ["binary_sensor.window"],
            "window b": ["binary_sensor.window_b"],
        },
        TELL,
        symbols={**symbols, **{f"{key} b": kind for key, kind in symbols.items()}}
        if own
        else None,
    )
    assert (lights, safety, windows) == ("1 not known",) * 3
    assert "Have a look at this" in check
    assert "Everything is shut" not in check
    section = check.split("Not known", 1)[1]
    assert all(name in section for name in ("lamp", "smoke", "window"))


@pytest.mark.parametrize(
    ("group", "entity", "about"),
    [
        ("light", "light.a", {}),
        ("cover", "cover.a", {"device_class": "blind"}),
        ("wing", "binary_sensor.a", WINDOW),
        ("safety", "binary_sensor.a", SMOKE),
        ("power", "switch.a", {}),
    ],
)
def test_an_open_list_names_who_says_nothing(
    group: str, entity: str, about: dict[str, Any]
) -> None:
    """A tap on the line must not say the opposite of it."""
    told, text = run_house(
        {entity: ("unavailable", about)},
        {"thing": [entity]},
        f"return [told('{group}'), listed('{group}')];",
    )
    assert told == "–"
    assert "Nothing is known about these at the moment:" in text
    assert "thing" in text
    assert "closed" not in text
    assert "no alarm" not in text


def test_a_lamp_without_an_entry_in_the_registry_counts() -> None:
    """A lamp from the configuration file has neither a device nor an entry."""
    on = run_house(
        {"light.yaml": ("on", {"friendly_name": "Hall"})},
        {"light.yaml": []},
        "return [told('light'), check()];",
    )
    assert on[0] == "1 on"
    assert "Lights on" in on[1]
    assert "All lights are off" not in on[1]
    off = run_house(
        {"light.yaml": ("off", {"friendly_name": "Hall"})},
        {"light.yaml": []},
        "return [told('light'), check()];",
    )
    assert off[0] == "off"
    assert "All lights are off" in off[1]


def test_half_of_a_device_does_not_speak_for_the_other_half() -> None:
    """Two lamps, two blinds or two contacts at one device."""
    told = run_house(
        {
            "light.a": ("off", {}),
            "light.b": ("unknown", {}),
            "cover.a": ("closed", {"current_position": 0}),
            "cover.b": ("unavailable", {}),
            "binary_sensor.a": ("off", WINDOW),
            "binary_sensor.b": ("unknown", WINDOW),
            "binary_sensor.smoke": ("off", SMOKE),
            "binary_sensor.gas": ("unknown", {"device_class": "gas"}),
        },
        {
            "lamps": ["light.a", "light.b"],
            "blinds": ["cover.a", "cover.b"],
            "windows": ["binary_sensor.a", "binary_sensor.b"],
            "detector": ["binary_sensor.smoke", "binary_sensor.gas"],
        },
        "return ['light', 'cover', 'wing', 'safety'].map(told);",
    )
    assert told == ["1 not known"] * 4


def test_what_is_known_is_told_beside_what_is_not() -> None:
    told = run_house(
        {
            "light.a": ("on", {}),
            "light.b": ("unknown", {}),
            "binary_sensor.a": ("on", SMOKE),
            "binary_sensor.b": ("unknown", SMOKE),
        },
        {
            "lamp": ["light.a"],
            "other lamp": ["light.b"],
            "smoke": ["binary_sensor.a"],
            "other smoke": ["binary_sensor.b"],
        },
        "return [told('light'), told('safety'), listed('light')];",
    )
    assert told[:2] == ["1 on, 1 not known", "Alarm!"]
    assert "other lamp" in told[2]


def test_the_plan_marks_what_is_not_known() -> None:
    """The symbol of a device that did not report looks like none that is off."""
    kinds = {
        "lamp": ("light", ["light.a"]),
        "blind": ("cover", ["cover.a"]),
        "window": ("contact", ["binary_sensor.window"]),
        "smoke": ("smoke", ["binary_sensor.smoke"]),
        "siren": ("siren", ["switch.siren"]),
    }
    tones = run_house(
        {
            "light.a": ("unknown", {}),
            "cover.a": ("unknown", {}),
            "binary_sensor.window": ("unknown", WINDOW),
            "binary_sensor.smoke": ("unknown", SMOKE),
            "switch.siren": ("unknown", {}),
        },
        {key: entities for key, (_, entities) in kinds.items()},
        "return Object.keys(page._floor.places).map((id) => page._liveOf(id))"
        ".map(({ tone, text }) => [tone, text]);",
        symbols={key: kind for key, (kind, _) in kinds.items()},
        alarms={"siren": [{"entity": "switch.siren", "alarm": True}]},
    )
    assert tones == [["unsure", "Not known"]] * 5


def test_a_disabled_detector_is_no_good_news() -> None:
    """A lamp that is disabled has its own line, a detector must be able to warn."""
    script = """
        page._hass.devices.lamp.disabled_by = "user";
        page._hass.devices.smoke.disabled_by = "user";
        return check();
    """
    check = run_house(
        {},
        {"lamp": ["light.a"], "smoke": ["binary_sensor.smoke"]},
        script,
        symbols={"lamp": "light", "smoke": "smoke"},
    )
    section = check.split("Not known", 1)[1]
    assert "smoke" in section
    assert "lamp" not in section
