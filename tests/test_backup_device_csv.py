"""The device list of a gateway backup as a CSV file."""

from __future__ import annotations

import csv
import io
from typing import Any

import pytest
from homeassistant.auth.models import User
from homeassistant.core import HomeAssistant

from custom_components.opus_greennet.config_backup.device_csv import (
    device_csv,
    text_cell,
)
from custom_components.opus_greennet.config_backup.manager import BackupManager
from custom_components.opus_greennet.config_backup.store import BackupFileError
from custom_components.opus_greennet.config_backup.texts import set_language
from tests.fake_gateway import FakeGateway, device_object
from tests.test_backup_api import Login, login, manager
from tests.test_backup_emergency_sheet import OTHER, OWN, _backup, _link, _switch
from tests.test_config_backup import DEVICE_KEY, PASSWORD, _gateway_backup, admin

__all__ = ["admin", "login", "manager"]


def _rows(content: str, delimiter: str) -> list[list[str]]:
    assert content.startswith("\ufeff")
    return list(csv.reader(io.StringIO(content[1:], newline=""), delimiter=delimiter))


@pytest.mark.parametrize(
    ("text", "cell"),
    [
        ("Küche", "Küche"),
        ("=1+1", "'=1+1"),
        ("Hall;=1+1;x", "Hall;'=1+1;x"),
        ('Hall, "=1+1"', 'Hall, "\'=1+1"'),
        ("=1;@a,+1", "'=1;'@a,'+1"),
        ("Hall; cellar, 1-2", "Hall; cellar, 1-2"),
        ("+49", "'+49"),
        ("-Licht", "'-Licht"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("＝1", "'＝1"),
        ("\t=1", "'=1"),
        ("a\r\n=1", "a =1"),
        ("007", '="007"'),
        ("1-2", '="1-2"'),
        ("05E00001", '="05E00001"'),
        ("5. Mai", '="5. Mai"'),
        ("(1)", '="(1)"'),
        ("10%", '="10%"'),
        ("WAHR", '="WAHR"'),
        ("3. März", '="3. März"'),
        ("Mai", "Mai"),
        ("Kind 1", "Kind 1"),
        ("1.OG", "1.OG"),
        ('x";=1', "x\";'=1"),
        ("", ""),
    ],
)
def test_a_text_is_neither_run_nor_converted(text: str, cell: str) -> None:
    """Names come from the gateway and can look like anything."""
    assert text_cell(text) == cell


def test_every_device_is_a_row_for_a_german_excel(german_backup_texts: None) -> None:
    """Semicolons, umlauts, whole IDs, a number and a date."""
    set_language("de")
    tables = {
        "inbound": [_link("FEF00001", rocker="A0AI")],
        "outbound": [_link(OTHER, None)],
    }
    light = _switch(
        "05000001",
        "Licht; Süd",
        "Küche",
        tables=tables,
        dbm=-70.5,
        lastSeen="2026-12-24T07:12:07.267+0100",
        remanCode=DEVICE_KEY,
        productId="004000000003",
        configuration={"parameters": [{"key": "timer", "value": 300.0, "unit": "s"}]},
    )
    sensor = device_object("0512E003", "D5-00-01", friendly_id=OWN, location="Bad")
    odd = _switch("05000002", '=HYPERLINK("x")', None, dbm=0, lastSeen="gestern")
    file = device_csv(
        _backup(light, odd, sensor),
        {},
        [OWN, OTHER],
        lambda text: text.replace(OWN, "<gateway-id>"),
        {"05000001": "=1+1\nhinter dem Schrank", "05000002": f"an {OWN}"},
    )
    header, *rows = _rows(file["content"], ";")
    assert rows[2][10] == "an <gateway-id>"
    assert header == [
        "Name",
        "Raum",
        "Typ",
        "Artikelnummer",
        "Produktstatus",
        "Geräte-ID",
        "Letzte Meldung",
        "Funkstärke (dBm)",
        "Einstellungen",
        "Verknüpfungen",
        "Deine Notiz",
    ]
    assert [row[5] for row in rows] == ['="0512E003"', '="05000001"', '="05000002"']
    assert rows[0][0] == "<gateway-id>"
    assert rows[1] == [
        "Licht; Süd",
        "Küche",
        "Schalter (D2-01-01)",
        # Excel would make 563035 of the number alone.
        '="563.035"',
        "Auslaufmodell, Nachfolger 563.076",
        '="05000001"',
        "2026-12-24 07:12",
        "-70,5",
        "Timer: 300 s",
        "Geschaltet von: FEF00001 (Wippe A0AI) · Meldet an: anderes Gateway (…0C0D)",
        "'=1+1 hinter dem Schrank",
    ]
    assert rows[2][0] == '\'=HYPERLINK("x")' and rows[2][6:8] == ["", ""]
    # Not known, so not guessed.
    assert rows[2][3:5] == ["", ""]
    for secret in (OWN, OTHER, DEVICE_KEY):
        assert secret not in file["content"]


def test_a_gateway_in_the_list_shows_only_the_end_of_its_id() -> None:
    """Its ID is its factory password."""
    file = device_csv(
        _backup(device_object(OWN, "D2-01-01", friendly_id="Lamp;=1+1")),
        {},
        [OWN],
        lambda text: text.replace(OWN, "<gateway-id>"),
    )
    assert _rows(file["content"], ",")[1][5] == "…C3D4"
    assert OWN not in file["content"]
    # An Excel that splits at the other sign finds no formula either.
    assert '"Lamp;\'=1+1"' in file["content"]


def test_an_english_page_writes_commas() -> None:
    """An English Excel does not split at semicolons."""
    file = device_csv(
        _backup(_switch("05000001", "Lamp", "Hall", dbm=-70.5), created=None),
        {},
        [],
        str,
    )
    header, row = _rows(file["content"], ",")
    assert header[3:5] == ["Article number", "Product status"]
    assert header[6:8] == ["Last message", "Signal (dBm)"]
    assert row[7] == "-70.5"


async def test_the_list_comes_out_of_a_backup_and_leaves_nothing_behind(
    hass: HomeAssistant, gateway: FakeGateway, german_backup_texts: None
) -> None:
    """It is built for the answer: no file, no request to the gateway."""
    manager, _, backup_id = await _gateway_backup(hass, gateway)
    before = {p.name: p.read_bytes() for p in manager.store.folder.iterdir()}
    content = (await manager.async_gateway_csv(backup_id, PASSWORD))["content"]
    assert '"Rollo Süd";"Bad";' in content
    assert gateway.eurid.casefold() not in content.casefold()
    assert DEVICE_KEY not in content
    assert {p.name: p.read_bytes() for p in manager.store.folder.iterdir()} == before
    assert gateway.requests == []
    with pytest.raises(BackupFileError, match="Falsches Passwort"):
        await manager.async_gateway_csv(backup_id, "falsch-falsch-falsch")


async def test_only_administrators_get_the_list(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    manager: BackupManager,  # noqa: F811
    login: Login,  # noqa: F811
) -> None:
    """The command works over the connection."""
    _, _, backup_id = await _gateway_backup(hass, gateway)
    fields: dict[str, Any] = {"backup_id": backup_id, "password": PASSWORD}
    async with (await login(admin)).connect() as call:
        answer = await call("gateway_csv", **fields, language="en")
        assert answer["result"]["name"].endswith("_Device-list.csv")
    user = await hass.auth.async_create_user("User", group_ids=["system-users"])
    async with (await login(user)).connect() as call:
        answer = await call("gateway_csv", **fields)
        assert answer["error"]["code"] == "unauthorized"
