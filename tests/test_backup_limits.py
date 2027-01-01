"""Backup files with more, longer or other values than this page writes."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from time import process_time
from typing import Any

import pytest
from homeassistant.core import HomeAssistant

from custom_components.opus_greennet.config_backup import gateway_engine, ha_engine
from custom_components.opus_greennet.config_backup.manager import BackupManager
from custom_components.opus_greennet.config_backup.manager_parts.common import _masked
from custom_components.opus_greennet.config_backup.store import BackupStore
from custom_components.opus_greennet.coordinator import (
    gateway_mask,
    mask_gateway_identifiers,
)

# Far more than any of this takes on a slow machine.
PATIENCE = 5.0
HOME: dict[str, Any] = {
    "format": "ha-integration-backup",
    "format_version": 1,
    "integration": "opus_greennet",
    "gateways": [],
    "areas": [],
    "devices": [],
    "entities": [],
}


def _file(**values: Any) -> bytes:
    return json.dumps(HOME | values).encode()


def _seconds(work: Callable[[], object]) -> float:
    """Return the computing time, which other processes do not change."""
    start = process_time()
    work()
    return process_time() - start


@pytest.mark.parametrize(
    "prefix", ["actions", "undo", "lock.unlock", "FEEDBEEF (F6-02-01)", ", FEEDBEEF"]
)
def test_a_file_hides_nothing_but_gateway_ids(prefix: str) -> None:
    """Neither a field of the answer nor what a restore would do."""
    backup = {"gateways": [{"title": "Haus", "prefix": prefix}]}
    shown = {"actions": ["lock.unlock: FEEDBEEF (F6-02-01), FEEDBEEF"], "undo": True}
    assert _masked(shown, gateway_mask(*ha_engine.gateway_ids(backup))) == shown
    assert gateway_engine.source_eurid({"eurid": prefix}) is None
    info = {"systemInfo": {"eurid": prefix, "serialNumber": prefix}}
    assert gateway_engine.source_eurid({"system_info": info}) is None
    assert gateway_engine.source_serial({"system_info": info}) is None


def test_ids_are_hidden_wherever_they_are() -> None:
    mask = gateway_mask("a1b2c3d4", "AABB0011", "SN-4711", "OPUS-AABB0011-9", None, "")
    for text, shown in (
        ("x A1B2C3D4, aabb0011!", "x <gateway-id>, <gateway-id>!"),
        ("00A1B2C3D400", "00<gateway-id>00"),
        ("A1B2C3D4AABB0011", "<gateway-id><gateway-id>"),
        ("opus-aabb0011-9 sn-4711", "<gateway-id> <gateway-id>"),
        ("A1B2C3D", "A1B2C3D"),
        ("", ""),
    ):
        assert mask(text) == shown
    assert mask_gateway_identifiers("A1B2C3D4") == "A1B2C3D4"


def test_many_ids_are_hidden_as_fast_as_one() -> None:
    """Home Assistant stands still while a single long search runs."""
    ids = [f"{number:08X}" for number in range(100_000)]
    text = "Z" * 100_000 + ids[-1]

    def work() -> None:
        mask = gateway_mask(*ids)
        assert mask(text) == "Z" * 100_000 + "<gateway-id>"
        for number in range(1000):
            mask(str(number))

    assert _seconds(work) < PATIENCE


async def test_a_file_cannot_rename_a_field_of_the_answer(hass: HomeAssistant) -> None:
    """The page would take an undo for an ordinary backup."""
    manager = BackupManager(hass)
    gateways = [{"title": "Haus", "prefix": "undo"}]
    backup_id = await manager.async_import(_file(gateways=gateways, safety={}))
    assert (await manager.async_show(backup_id))["details"]["undo"] is True


def test_many_gateways_do_not_hold_up_the_list(tmp_path: Path) -> None:
    """Their IDs were collected once more for each of them."""
    files = BackupStore(tmp_path / "backups")
    gateways = [{"title": "a", "prefix": f"{n:08X}"} for n in range(200)]
    files.import_file(_file(gateways=gateways))
    calls = 0
    collect = ha_engine.gateway_ids

    def counted(backup: dict[str, Any]) -> set[str]:
        nonlocal calls
        calls += 1
        return collect(backup)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ha_engine, "gateway_ids", counted)
        (listed,) = files.describe_all()
    assert listed["gateways"] == ["a"] * 200 and calls == 1
