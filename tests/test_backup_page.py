"""What the real backup page shows, run in Node.js without a browser."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from custom_components.opus_greennet import config_backup
from tests.house_page import _BROWSER

FRONTEND = Path(config_backup.__file__).parent / "frontend"
MADE = "The page made this backup"
FOREIGN = "This file was uploaded."


def _run(script: str) -> Any:
    """Return what the script returns; it finds the parts of the page by name."""
    if (node := shutil.which("node")) is None:
        pytest.skip("Node.js is not installed")
    code = f"""{_BROWSER}
const folder = {json.dumps(FRONTEND.as_uri())};
const load = (name) => import(`${{folder}}/opus-backup-${{name}}.js`);
const tools = await load("tools");
const {{ withJobs }} = await load("jobs");
const {{ withView }} = await load("view");
const links = await import(`${{folder}}/opus-link-edit.js`);
Object.assign(tools.shared, {{ german: false, locale: {{ language: "en" }} }});
const text = (...nodes) => nodes.flat(9).filter(Boolean)
  .map((node) => node.textContent).join(" ");
const answer = async () => {{ {script} }};
console.log(JSON.stringify(await answer()));
"""
    done = subprocess.run(
        [node, "--input-type=module", "-e", code],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _shown(kind: str, *, open_: bool, undo: bool, **backup: Any) -> str:
    """Return the page of one backup."""
    values = {
        "id": "one",
        "kind": kind,
        "encryption": "key",
        "stored_at": "2026-12-01T12:00:00Z",
        "safety": False,
        "uploaded": False,
    } | backup
    shown: str = _run(f"""
  class Page extends withJobs(withView(Object)) {{
    _note(tone, ...nodes) {{ return tools.el("div", {{}}, ...nodes.filter(Boolean)); }}
    _button(name) {{ return tools.el("button", {{}}, name); }}
    _iconButton() {{ return null; }}
    _switch(name) {{ return tools.el("div", {{}}, name); }}
    _steps() {{ return null; }}
    _summary() {{ return ""; }}
    _checkLine() {{ return null; }}
    _openCard(...nodes) {{ return tools.el("div", {{}}, ...nodes.filter(Boolean)); }}
    _undoDevices() {{ return []; }}
    _devices() {{ return []; }}
  }}
  const backup = {json.dumps(values)};
  const inside = {json.dumps({"undo": undo} if open_ else None)};
  const page = Object.assign(new Page(), {{
    _backup: backup, _selected: "one", _loaded: [1], _password: inside && "x",
    _info: {{ backups: [backup], gateways: [] }}, _job: null,
    _opened: backup.kind === "gateway" ? inside : null,
    _details: backup.kind === "ha" ? inside : null }});
  return text(page._detail(backup));
""")
    return shown


@pytest.mark.parametrize("kind", ["ha", "gateway"])
def test_an_undo_from_elsewhere_is_told(kind: str) -> None:
    """Its name alone must not decide whether the page warns."""
    for uploaded in (False, True):
        shown = _shown(kind, open_=True, undo=True, uploaded=uploaded)
        assert FOREIGN in shown and MADE not in shown
    for open_ in (False, True):
        shown = _shown(kind, open_=open_, undo=True, safety=True, uploaded=True)
        assert FOREIGN in shown and MADE not in shown
    # One of the page itself, and a normal backup that was uploaded.
    assert FOREIGN not in _shown(kind, open_=True, undo=True, safety=True)
    assert MADE in _shown(kind, open_=False, undo=True, safety=True)
    shown = _shown(kind, open_=True, undo=False, uploaded=True)
    assert FOREIGN not in shown and MADE not in shown


@pytest.mark.parametrize("german", [False, True])
def test_a_word_of_a_file_is_only_a_word(german: bool) -> None:
    """Every object has these names already; the page has to open all the same."""
    names = ["constructor", "toString", "__proto__", "valueOf"]
    shown = _run(f"""
  tools.shared.german = {json.dumps(german)};
  const page = new (withView(Object))();
  const backup = {{ kind: "ha", encryption: null, ha_version: "1",
    skipped: {json.dumps(names)}, counts: {{ devices: 1, helpers: 1, configs: 1 }} }};
  return page._summary(backup);
""")
    assert all(name in shown for name in names)
    assert "native code" not in shown


@pytest.mark.parametrize("german", [True, False])
@pytest.mark.parametrize("first", [True, False])
def test_an_undo_is_only_promised_where_it_takes_all_back(
    first: bool, german: bool
) -> None:
    """The page cannot take back the first link of a device completely."""
    job = {
        "id": "check",
        "result": {
            "devices": [
                {"name": name, "changes": ["new"], "manual": [], "first_link": mark}
                for name, mark in (("Lamp", False), ("Socket", first))
            ]
        },
    }
    asked = _run(f"""
      const {{ GERMAN, LinkEditView }} = links;
      const t = (key, values = {{}}) => (({json.dumps(german)} && GERMAN[key]) || key)
        .replace(/\\{{(\\w+)\\}}/g, (_, name) => values[name]);
      let asked;
      const page = {{ _confirm: (title, lines) => {{ asked = lines; }} }};
      const view = Object.assign(Object.create(LinkEditView.prototype),
        {{ _kit: {{ t }}, _page: page }});
      view._write({json.dumps(job)}, {{ title: "Gateway" }});
      return asked;
    """)
    (line,) = (text for text in asked if "first" in text or "Vorher" in text)
    assert ("rückgängig machen" in line or "can undo" in line) is not first
    assert line.endswith(": Socket.") is first


def test_the_floor_plan_asks_with_the_same_sentence() -> None:
    """Links can be made there as well."""
    plan = Path(config_backup.__file__).parents[1] / "floor_plan" / "frontend"
    shown = _run(f"""
      const {{ withLinks }} = await import(
        {json.dumps((plan / "opus-plan-links.js").as_uri())});
      const page = Object.create(withLinks(class {{}}).prototype);
      const t = (key, {{ names = "" }} = {{}}) => key.replace("{{names}}", names);
      const device = {{ name: "Socket", changes: ["new"], errors: [],
        first_link: true }};
      const job = {{ result: {{ missing: [], devices: [device] }} }};
      Object.assign(page, {{ _texts: {{ links: {{}} }}, _words: t, _button: () => null,
        _savedFirst: (devices) => links.savedFirst(devices, t),
        _link: {{ allowed: true, job }} }});
      return text(page._checkedParts());
    """)
    assert "That applies to: Socket." in shown and "can undo" not in shown
