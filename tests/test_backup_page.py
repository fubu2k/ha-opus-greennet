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
Object.assign(tools.shared, {{ german: false, locale: {{ language: "en" }} }});
const text = (...nodes) => nodes.flat(9).filter(Boolean)
  .map((node) => node.textContent).join(" ");
const answer = () => {{ {script} }};
console.log(JSON.stringify(answer()));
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
