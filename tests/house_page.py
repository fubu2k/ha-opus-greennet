"""Run the real page of the house dashboard in Node.js, without a browser."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from custom_components.opus_greennet.floor_plan import PANEL_FILE as PLAN_FILE
from custom_components.opus_greennet.house import PANEL_FILE

# As much of a browser as the cards need: a tree with text and listeners.
_BROWSER = """
class Node {
  constructor(tag = "") {
    Object.assign(this, { localName: tag, children: [], dataset: {}, listeners: {},
      attributes: {}, className: "", onclick: null,
      style: { setProperty() {}, removeProperty() {} } });
    this.classList = { add: (...names) => { this.className += ` ${names.join(" ")}`; },
      contains: (name) => this.className.split(" ").includes(name),
      remove() {}, toggle() {} };
  }
  append(...nodes) { this.children.push(...nodes); }
  prepend(...nodes) { this.children.unshift(...nodes); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  getAttribute(name) { return this.attributes[name] ?? null; }
  addEventListener(name, run) { this.listeners[name] = run; }
  querySelector() { return null; }
  querySelectorAll() { return []; }
  attachShadow() { this.shadowRoot = new Node("shadow"); return this.shadowRoot; }
  get lastChild() { return this.children.at(-1); }
  get textContent() {
    return this.children.map((one) => (one instanceof Node ? one.textContent
      : String(one))).filter(Boolean).join(" ");
  }
  set textContent(text) { this.children = [text]; }
  click() { (this.onclick || this.listeners.click)?.({}); }
  all() {
    return [this, ...this.children.flatMap((one) => (one instanceof Node
      ? one.all() : []))];
  }
}
globalThis.HTMLElement = Node;
const pages = {};
globalThis.customElements = { get: (name) => pages[name],
  define: (name, page) => { pages[name] = page; } };
globalThis.document = { createElement: (tag) => (pages[tag] ? new pages[tag]()
  : new Node(tag)), createElementNS: (_, tag) => new Node(tag),
  addEventListener() {}, removeEventListener() {} };
globalThis.window = { dispatchEvent() {}, localStorage: { getItem: () => null,
  setItem() {} }, matchMedia: () => ({ matches: true }) };
globalThis.CustomEvent = class {};
"""


def run_house(
    states: dict[str, tuple[str, dict[str, Any]]],
    devices: dict[str, list[str]],
    script: str,
    *,
    symbols: dict[str, str] | None = None,
    registry: dict[str, dict[str, Any]] | None = None,
    connected: bool = True,
    **answer: Any,
) -> Any:
    """Show these devices on one floor and return what the script returns.

    ``devices`` names the entities of each device; an ID with a dot is an entity
    without a device and without an entry in the registry. Devices with a symbol
    belong to the gateway. The script finds the page in ``page``.
    """
    if (node := shutil.which("node")) is None:
        pytest.skip("Node.js is not installed")
    symbols = symbols or {}
    hass = {
        "connected": connected,
        "language": "en",
        "areas": {},
        "devices": {key: {"id": key, "name": key} for key in devices if "." not in key},
        "entities": {
            entity: {
                "entity_id": entity,
                "device_id": key,
                "platform": "opus_greennet" if key in symbols else "other",
                **(registry or {}).get(entity, {}),
            }
            for key, entities in devices.items()
            if "." not in key
            for entity in entities
        },
        "states": {
            entity: {"entity_id": entity, "state": state, "attributes": attributes}
            for entity, (state, attributes) in states.items()
        },
    }
    shown = {
        "admin": True,
        "automations": False,
        "own": list(symbols),
        "locked": [],
        "symbols": symbols,
        "alarms": {},
        "heating": {},
        "links": [],
        "floors": [
            {
                "id": "floor",
                "name": "Floor",
                "rooms": [],
                "places": {key: [0.5, 0.5] for key in devices},
            }
        ],
        **answer,
    }
    code = f"""
        {_BROWSER}
        await import({json.dumps(Path(PANEL_FILE).as_uri())});
        const opened = new pages["opus-house-panel"]();
        opened.replaceChildren = () => {{}};
        // The page starts by itself as soon as it knows Home Assistant.
        opened.panel = {{
          config: {{ plan_module: {json.dumps(PLAN_FILE.as_uri())} }} }};
        while (!pages["opus-house-view"]) await new Promise((done) => setTimeout(done));
        const page = new pages["opus-house-view"]();
        const sent = [];
        page._hass = {{ ...{json.dumps(hass)},
          callService: async (...call) => {{ sent.push(call); }} }};
        page._render = page._refresh = page._expect = () => {{}};
        page._adopt({json.dumps(shown)});
        const live = (group) => Object.keys(page._floor.places)
          .filter((id) => page._groupOf(id) === group)
          .map((id) => [id, page._liveOf(id)]);
        const told = (group) => page._stateOf(group, live(group));
        const listed = (group) => page._members(group, live(group)).textContent;
        const check = () => page._checkCard().textContent;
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
