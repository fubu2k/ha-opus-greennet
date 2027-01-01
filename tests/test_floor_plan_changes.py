"""Two pages that change the same floor plan."""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

import pytest

from custom_components.opus_greennet.floor_plan import PANEL_FILE
from tests.test_floor_plan import PICTURE, admin, ask, entry, page

__all__ = ["admin", "ask", "entry", "page"]

KITCHEN = {"name": "Kitchen", "box": [0, 0, 0.5, 0.5]}
BATH = {"name": "Bath", "box": [0.5, 0, 1, 0.5]}
LAMP = {"kind": "light", "at": [0.5, 0.25]}
WINDOW = {"kind": "window", "at": [0.25, 0], "wide": 0.1}


async def _floor(ask: Any) -> dict[str, Any]:  # noqa: F811
    floor: dict[str, Any] = (await ask("get"))["gateways"][0]["floors"][0]
    return floor


@pytest.mark.parametrize(
    ("command", "part", "first", "second"),
    [
        ("set_rooms", "rooms", [KITCHEN], [BATH]),
        ("set_signs", "signs", [LAMP], [{**LAMP, "kind": "smoke"}]),
        ("set_openings", "openings", [WINDOW], [{**WINDOW, "kind": "door"}]),
    ],
)
async def test_an_old_list_does_not_replace_a_newer_one(
    ask: Any,  # noqa: F811
    command: str,
    part: str,
    first: list[Any],
    second: list[Any],
) -> None:
    about = {"floor_id": (await ask("save_floor", name="A"))["floor_id"]}
    if part == "rooms":
        about["image_hidden"] = False
    # Both pages read the same floor, and the first one saves.
    read = (await _floor(ask))["revisions"]
    answer = await ask(command, **about, **{part: first}, revisions=read)
    saved = await _floor(ask)
    assert answer["revisions"] == saved["revisions"]
    assert await ask(command, **about, **{part: second}, revisions=read) == "changed"
    assert (await _floor(ask))[part] == saved[part]
    # Read again, the change can be made; so can the next one without reading.
    answer = await ask(command, **about, **{part: second}, revisions=saved["revisions"])
    answer = await ask(command, **about, **{part: []}, revisions=answer["revisions"])
    assert answer["revisions"] == read
    # A page from before an update does not send what it had read.
    assert "revisions" in await ask(command, **about, **{part: first})


async def test_other_parts_of_a_floor_do_not_stand_in_the_way(
    ask: Any,  # noqa: F811
) -> None:
    """One page draws the rooms, another one puts devices, windows and signs."""
    floor = (await ask("save_floor", name="A"))["floor_id"]
    read = (await _floor(ask))["revisions"]
    await ask("set_signs", floor_id=floor, signs=[LAMP], revisions=read)
    await ask("set_openings", floor_id=floor, openings=[WINDOW], revisions=read)
    await ask("set_image", floor_id=floor, image=PICTURE, revisions=read)
    await ask("place", floor_id=floor, device_id="gateway", at=[0.5, 0.5])
    rooms = {"floor_id": floor, "rooms": [KITCHEN], "image_hidden": True}
    assert "revisions" in await ask("set_rooms", **rooms, revisions=read)
    saved = await _floor(ask)
    assert [len(saved[part]) for part in ("rooms", "signs", "openings")] == [1, 1, 1]


@pytest.mark.parametrize("drawn", [True, False])
async def test_a_plan_is_not_turned_twice(ask: Any, drawn: bool) -> None:  # noqa: F811
    """Two pages that turn the same plan want it turned once."""
    floor = (await ask("save_floor", name="A"))["floor_id"]
    if drawn:
        await ask("set_image", floor_id=floor, image=PICTURE)
    await ask("set_rooms", floor_id=floor, rooms=[KITCHEN], image_hidden=False)
    read = (await _floor(ask))["revisions"]
    turn = {
        "floor_id": floor,
        "image": PICTURE if drawn else None,
        "turned": 1,
        "revisions": read,
    }
    await ask("set_image", **turn)
    once = await _floor(ask)
    assert once["rooms"][0]["box"] == [0.5, 0, 1, 0.5]
    assert await ask("set_image", **turn) == "changed"
    assert await _floor(ask) == once


async def test_a_turn_waits_for_what_was_drawn_meanwhile(ask: Any) -> None:  # noqa: F811
    floor = (await ask("save_floor", name="A"))["floor_id"]
    read = (await _floor(ask))["revisions"]
    await ask("set_rooms", floor_id=floor, rooms=[KITCHEN], image_hidden=False)
    turn = {"floor_id": floor, "image": None, "turned": 1}
    assert await ask("set_image", **turn, revisions=read) == "changed"
    assert (await _floor(ask))["rooms"] == [KITCHEN]


def _page(script: str) -> Any:
    """Run what the page does to save, with a server that only takes notes."""
    if (node := shutil.which("node")) is None:
        pytest.skip("Node.js is not installed")
    placing = PANEL_FILE.with_name("opus-plan-placing.js").as_uri()
    code = f"""
        globalThis.window = {{ dispatchEvent() {{}} }};
        globalThis.CustomEvent = class {{}};
        const {{ withPlacing }} = await import({json.dumps(placing)});
        const page = new (withPlacing(class {{}}))();
        const sent = [];
        const answers = [];
        Object.assign(page, {{ _unsent: new Map(), _changes: new WeakMap(),
          _texts: {{ errors: {{ changed: "x" }} }}, isConnected: true, read: 0,
          _render() {{}}, _read() {{ this.read += 1; }},
          async _send(message) {{
            sent.push(structuredClone(message));
            const answer = answers.shift();
            if (answer?.code) throw answer;
            return answer;
          }} }});
        const result = await (async () => {{ {script} }})();
        console.log(JSON.stringify(result));
        process.exit();
    """
    done = subprocess.run(  # noqa: S603
        [node, "--input-type=module", "-e", code],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_the_page_sends_what_it_had_read_and_keeps_what_it_gets() -> None:
    """Only the mark of its own change: another part can be newer than it knows."""
    sent, marks = _page("""
        const floor = { revisions: { rooms: "r1", signs: "s1" } };
        answers.push({ revisions: { rooms: "r2", signs: "s2" } });
        const save = (type) => page._sendLater(type,
          page._drawnFrom(floor, ["rooms"], { type }));
        save("first");
        save("second");
        await page._saved;
        return [sent, floor.revisions];
    """)
    assert [message["revisions"] for message in sent] == [
        {"rooms": "r1", "signs": "s1"},
        {"rooms": "r2", "signs": "s1"},
    ]
    assert marks["signs"] == "s1"


def test_what_was_begun_before_a_reading_keeps_its_old_mark() -> None:
    """A room is dragged while the page reads the change of somebody else."""
    sent = _page("""
        const old = { revisions: { rooms: "r1" } };
        const floor = { revisions: { rooms: "r2" } };
        page._sendLater("rooms", page._drawnFrom(floor, ["rooms"], {}, old));
        await page._saved;
        return sent;
    """)
    assert sent == [{"revisions": {"rooms": "r1"}}]


def test_the_page_says_that_a_plan_was_changed_and_reads_it_again() -> None:
    error, read = _page("""
        answers.push({ code: "changed" });
        const floor = { revisions: { rooms: "r1" } };
        page._sendLater("rooms", page._drawnFrom(floor, ["rooms"], {}));
        await page._saved;
        return [page._error, page.read];
    """)
    assert error == "changed"
    assert read == 1
