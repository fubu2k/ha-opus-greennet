"""What the start page says while nothing is known about the devices."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from custom_components.opus_greennet.start_page import PANEL_FILE


def _told(language: str, *states: str) -> dict[str, Any]:
    """Return the headline and the tile of the devices for these states."""
    if (node := shutil.which("node")) is None:
        pytest.skip("Node.js is not installed")
    page = Path(PANEL_FILE).read_text(encoding="utf-8")
    # The class is not exported, so the page hands it over when it registers.
    code = f"""
        class Node {{
          constructor(tag = "") {{
            Object.assign(this, {{ tag, children: [], className: "" }});
          }}
          append(...nodes) {{ this.children.push(...nodes); }}
          setAttribute() {{}}
          get text() {{
            return this.children.map((one) => one.text ?? String(one)).join(" ");
          }}
          tones() {{
            return [this.className, ...this.children.flatMap((one) =>
              (one.tones ? one.tones() : []))].filter(Boolean);
          }}
        }}
        globalThis.HTMLElement = Node;
        globalThis.document = {{ createElement: (tag) => new Node(tag) }};
        let Page = null;
        globalThis.customElements = {{ get: () => null,
          define: (_, found) => {{ Page = found; }} }};
        {page}
        const page = Object.create(Page.prototype);
        Object.defineProperty(page, "_texts", {{
          value: TEXTS[{json.dumps(language)}] }});
        Object.assign(page, {{ _gateways: [{{ title: "Home", devices:
            {json.dumps([{"status": state} for state in states])} }}],
          _info: {{}}, _read: new Set(["info", "check", "steps"]), _url: () => null,
          _latestBackup: () => null }});
        const [tone, , title, text] = page._headline([]);
        const tile = page._status().children[1];
        console.log(JSON.stringify({{ tone, title, text, tile: tile.text,
          green: tile.tones().some((name) => name.split(" ").includes("good")) }}));
    """
    done = subprocess.run(  # noqa: S603
        [node, "--input-type=module", "-e", code],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    told: dict[str, Any] = json.loads(done.stdout)
    return told


@pytest.mark.parametrize(
    ("language", "title", "text"),
    [
        (
            "en",
            "Not everything could be checked",
            "Nothing is known about the devices yet.",
        ),
        (
            "de",
            "Nicht alles ließ sich prüfen",
            "Über die Geräte ist noch nichts bekannt.",
        ),
    ],
)
def test_nothing_known_is_not_all_right(language: str, title: str, text: str) -> None:
    told = _told(language, "unknown", "unknown")
    assert (told["tone"], told["title"], told["text"]) == ("", title, text)
    assert text in told["tile"]
    assert told["green"] is False


def test_a_few_silent_devices_are_named_beside_the_rest() -> None:
    told = _told("en", "ok", "unknown")
    assert told["tone"] == "good"
    assert "Nothing is known about 1 device yet." in told["text"]
    assert "Nothing stands out" not in told["tile"]
    assert (
        "Nothing is known about 2 devices yet."
        in (_told("en", "ok", "unknown", "unknown")["text"])
    )


def test_all_is_right_when_every_device_was_checked() -> None:
    told = _told("en", "ok", "ok")
    assert (told["tone"], told["text"]) == ("good", "Nothing waits for you.")
    assert told["green"] is True
    assert "Nothing stands out" in told["tile"]
