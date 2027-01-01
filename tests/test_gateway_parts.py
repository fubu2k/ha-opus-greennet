"""The parts of the coordinator stay apart, small, and tell what they hold.

These tests read the source and the diagnostics. They fail when a part starts
to import one it must not know, when a class grows into the next catch-all,
or when a part reports something that could name a device.
"""

from __future__ import annotations

import ast
import json
from graphlib import TopologicalSorter
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant

from custom_components.opus_greennet.diagnostics import (
    async_get_config_entry_diagnostics,
)
from tests.fake_gateway import FakeGateway, device_object
from tests.ha_helpers import setup_bridge

INTEGRATION = Path(__file__).resolve().parents[1] / "custom_components/opus_greennet"
GATEWAY = INTEGRATION / "gateway"

# Which parts each part may import. A part missing here may import none.
# Calls run one way only: whoever is imported never imports back, and what a
# part has to tell the others goes through a function it was given.
MAY_IMPORT: dict[str, set[str]] = {
    "commands": {
        "cover_runs",
        "errors",
        "feedback",
        "radio",
        "radio_journal",
        "sent_commands",
    },
    "feedback": {"cover_runs", "errors", "radio_journal"},
    "inventory": {"device_notices"},
    "links": {"radio"},
    "pairing": {"errors", "radio"},
    "radio": {"errors", "radio_journal"},
    "settings": {"errors", "radio", "radio_journal", "setting_guards"},
    "telegrams": {
        "cover_runs",
        "feedback",
        "inventory",
        "radio_journal",
        "sent_commands",
        "usage_feed",
    },
}
# What a part may import besides other parts: what knows neither the parts nor
# who uses them. Anything else is refused, also a module added later: the
# coordinator, the entities, the pages and the actions sit above the parts.
BELOW_THE_PARTS = {
    "api",
    "const",
    "enocean_device",
    "last_change",
    "protocol",
    "radio_path",
    "reception_days",
    "usage",
    "stores",
    "wire",
}
MAX_CLASS_LINES = 800
# The coordinator is what everything else talks to: about a hundred public
# methods that pass a call on, and the building of the parts. It may not grow.
MAX_COORDINATOR_LINES = 1050
# Parts without a state of their own, and the one that reports as the stream.
NOTHING_TO_REPORT = {"_links"}
REPORTS_AS_STREAM = {"_connection"}

PARTS = sorted(path.stem for path in GATEWAY.glob("*.py") if path.stem != "__init__")


PACKAGE = "custom_components.opus_greennet"


def _imports(path: Path) -> tuple[set[str], set[str]]:
    """Return the parts and the other modules of the integration a file imports.

    Every import counts, also one inside a function or for type checking only.
    """
    absolute: list[str] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            absolute += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            prefix = {0: "", 1: f"{PACKAGE}.gateway.", 2: f"{PACKAGE}."}[node.level]
            module = prefix + (node.module or "")
            # ``from package import name`` may name a module as well.
            absolute += [f"{module.rstrip('.')}.{alias.name}" for alias in node.names]
    parts: set[str] = set()
    others: set[str] = set()
    for name in absolute:
        if not name.startswith(f"{PACKAGE}."):
            continue
        first, _, rest = name.removeprefix(f"{PACKAGE}.").partition(".")
        if first != "gateway":
            others.add(first)
        elif rest:
            parts.add(rest.split(".")[0])
    return parts, others


@pytest.mark.parametrize("part", PARTS)
def test_a_part_imports_only_the_parts_it_may(part: str) -> None:
    parts, others = _imports(GATEWAY / f"{part}.py")
    assert parts - MAY_IMPORT.get(part, set()) == set()
    assert others - BELOW_THE_PARTS == set()


def test_the_allowed_imports_have_no_way_back() -> None:
    """The table itself must not allow a circle."""
    assert set(MAY_IMPORT) <= set(PARTS)
    assert {name for names in MAY_IMPORT.values() for name in names} <= set(PARTS)
    # Raises CycleError for a circle.
    assert tuple(TopologicalSorter(MAY_IMPORT).static_order())


def test_the_check_of_the_imports_finds_every_kind(tmp_path: Path) -> None:
    """A check that overlooks an import would pass for ever."""
    source = tmp_path / "part.py"
    source.write_text(
        "import custom_components.opus_greennet.house.page\n"
        "import custom_components.opus_greennet.gateway.catalog as catalog\n"
        "from .radio import RadioChannel\n"
        "from . import feedback\n"
        "from ..coordinator import OpusGreenNetCoordinator\n"
        "from .. import cover\n"
        "from ..const import DOMAIN\n"
        "from homeassistant.core import HomeAssistant\n"
        "if TYPE_CHECKING:\n"
        "    from custom_components.opus_greennet.gateway.settings import X\n"
        "def later():\n"
        "    from custom_components.opus_greennet import sensor\n"
        "    from custom_components.opus_greennet.gateway import links\n",
        encoding="utf-8",
    )
    parts, others = _imports(source)
    assert parts == {"catalog", "radio", "feedback", "settings", "links"}
    assert others == {"house", "coordinator", "cover", "const", "sensor"}


def _class_lines(path: Path) -> dict[str, int]:
    return {
        node.name: (node.end_lineno or node.lineno) - node.lineno + 1
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.ClassDef)
    }


@pytest.mark.parametrize("part", PARTS)
def test_no_class_of_a_part_grows_too_large(part: str) -> None:
    sizes = _class_lines(GATEWAY / f"{part}.py")
    assert {name: size for name, size in sizes.items() if size > MAX_CLASS_LINES} == {}


def test_the_coordinator_does_not_grow() -> None:
    """New work belongs into a part, the coordinator only passes it on."""
    size = _class_lines(INTEGRATION / "coordinator.py")["OpusGreenNetCoordinator"]
    assert size <= MAX_COORDINATOR_LINES


async def test_every_part_reports_and_names_nothing(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    """Counts and yes or no only: a text could be a name or an address."""
    gateway.devices = [
        device_object("DEV1", "D2-01-01", states=[{"key": "switch", "value": "off"}]),
        device_object("COV1", "D2-05-00", states=[{"key": "position", "value": 0}]),
    ]
    entry = await setup_bridge(hass, gateway)
    coordinator = entry.runtime_data.coordinator
    await coordinator.async_turn_on("DEV1")
    await coordinator.async_set_cover_position("COV1", 50)

    report = coordinator.parts_diagnostics()

    held = {
        name
        for name, value in vars(coordinator).items()
        if type(value).__module__.startswith("custom_components.opus_greennet.gateway.")
    }
    assert held - NOTHING_TO_REPORT - REPORTS_AS_STREAM == {
        f"_{name}" for name in report
    }
    for name in held - NOTHING_TO_REPORT:
        assert callable(getattr(vars(coordinator)[name], "diagnostics", None)), name
    for name in NOTHING_TO_REPORT:
        assert not hasattr(vars(coordinator)[name], "diagnostics"), name
    for part, facts in report.items():
        assert facts, part
        for key, value in facts.items():
            assert value is None or type(value) in (int, bool), (part, key)
    assert report["inventory"]["devices"] == 2
    assert report["commands"]["outputs_commanded"] == 2
    assert report["radio_journal"]["entries"] >= 2
    assert report["radio"]["queue_depth"] == 0

    download = await async_get_config_entry_diagnostics(hass, entry)
    assert download["gateway"]["parts"] == json.loads(json.dumps(report))
    assert download["gateway"]["parts"] == coordinator.parts_diagnostics()
