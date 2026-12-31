"""The Python files that the checks of the source text look at."""

from __future__ import annotations

from pathlib import Path

from script.check_coverage import INTEGRATION, gated_modules

ROOT = Path(__file__).resolve().parents[1]


def core_modules() -> list[Path]:
    """Return the modules of the integration and the parts of its coordinator."""
    return [ROOT / INTEGRATION / name for name in gated_modules(ROOT)]
