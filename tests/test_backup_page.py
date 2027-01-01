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
