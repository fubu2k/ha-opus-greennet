"""Tests for the read-only gateway backup (tools/ha_backup/gateway_backup.py)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from tools.ha_backup import gateway_backup as gb

ACTUATOR = "0000AA01"
SENSOR = "0000BB02"
HEATZONE = "0000CC03"


def _doc(**body: Any) -> dict[str, Any]:
    return {"header": {"httpStatus": 200, "gateway": "OPUS-IQ-DOT v1.21.30"}, **body}


def _devices() -> list[dict[str, Any]]:
    return [
        {
            "deviceId": ACTUATOR,
            "friendlyId": "Kueche-Licht",
            "location": "Kueche",
            "eeps": [{"eep": "D2-01-01"}],
            "remanCode": "SECRET-REMAN",
            "iotLabel": "SECRET-LABEL",
            "repeaterState": "off",
            "configuration": {"parameters": [{"key": "ledColor", "value": "green"}]},
            "linkTables": {"outbound": [{"deviceId": "GATEWAY"}]},
        },
        {
            "deviceId": SENSOR,
            "friendlyId": "Fenster",
            "eeps": [{"eep": "D2-06-40"}],
            "linkTables": {},
        },
        {"deviceId": "../../evil", "friendlyId": "invalid"},
    ]


class FakeGateway:
    """Records every request; answers like a 1.21.30 gateway."""

    def __init__(self, *, fail: set[str] | None = None, https_login: bool = False):
        self.requests: list[tuple[str, str]] = []
        self.fail = fail or set()
        self.https_login = https_login

    def app(self) -> web.Application:
        app = web.Application()
        app.router.add_route("*", "/{tail:.*}", self.handle)
        return app

    async def handle(self, request: web.Request) -> web.Response:
        self.requests.append((request.method, request.path_qs))
        path = request.path
        if request.method != "GET":
            if path in ("/auth/login", "/auth/logout"):
                return web.json_response({"token": "tok"} if "login" in path else {})
            return web.json_response({}, status=405)
        if self.https_login:
            if request.headers.get("Authorization") != "Bearer tok":
                return web.json_response({}, status=401)
            path = path.removeprefix("/api/core")
        if path in self.fail:
            return web.json_response(
                {"header": {"httpStatus": 500, "code": 9999, "message": "kaputt"}},
                status=500,
            )
        if path == "/system/info":
            return web.json_response(_doc(systemInfo={"version": "1.21.30"}))
        if path == "/devices":
            if request.query.get("category") == "Heating":
                return web.json_response(_doc(devices=[{"deviceId": HEATZONE}]))
            return web.json_response(_doc(devices=_devices()))
        if path == "/devices/states":
            return web.json_response(_doc(states=[{"deviceId": ACTUATOR}]))
        if path.startswith("/devices/"):
            part = path.rsplit("/", 1)[-1]
            return web.json_response(_doc(**{part: {"read": True}}))
        return web.json_response({}, status=404)


async def _no_pause(_: float) -> None:
    return None


async def _run(
    gw: FakeGateway, *, radio: bool, user: str | None = None
) -> dict[str, Any]:
    server = TestServer(gw.app())
    await server.start_server()
    try:
        url = f"http://{server.host}:{server.port}"
        async with gb.GatewayClient(url, user, "pw" if user else None, True) as client:
            return await gb.read_gateway(
                client, radio=radio, progress=lambda _: None, pause=_no_pause
            )
    finally:
        await server.close()


async def test_cache_only_backup_reads_three_documents_and_only_gets() -> None:
    gw = FakeGateway()
    backup = await _run(gw, radio=False)
    assert [r[1] for r in gw.requests] == [
        "/system/info",
        "/devices",
        "/devices/states",
    ]
    assert all(method == "GET" for method, _ in gw.requests)
    assert [d["deviceId"] for d in backup["devices"]] == [ACTUATOR, SENSOR]
    assert backup["radio_reads"] == {} and backup["errors"] == []
    assert backup["devices"][0]["remanCode"] == "SECRET-REMAN"


async def test_radio_backup_reads_actuators_and_heating_calendars_only() -> None:
    gw = FakeGateway()
    backup = await _run(gw, radio=True)
    paths = [r[1] for r in gw.requests]
    assert f"/devices/{ACTUATOR}/configuration" in paths
    assert f"/devices/{ACTUATOR}/linkTables" in paths
    assert f"/devices/{ACTUATOR}/repeaterState" in paths
    assert not any(SENSOR in p for p in paths)
    assert not any("evil" in p for p in paths)
    assert f"/devices/{HEATZONE}/calendar" in paths
    assert set(backup["radio_reads"][ACTUATOR]) == set(gb.RADIO_PARTS)
    assert HEATZONE in backup["calendars"]
    assert all(method == "GET" for method, _ in gw.requests)
    assert len(paths) == len(set(paths))  # nothing repeated


async def test_failed_radio_read_is_recorded_not_retried() -> None:
    gw = FakeGateway(fail={f"/devices/{ACTUATOR}/linkTables"})
    backup = await _run(gw, radio=True)
    assert [r[1] for r in gw.requests].count(f"/devices/{ACTUATOR}/linkTables") == 1
    assert backup["errors"][0]["path"] == f"/devices/{ACTUATOR}/linkTables"
    assert "linkTables" not in backup["radio_reads"][ACTUATOR]


async def test_failed_device_list_aborts() -> None:
    with pytest.raises(gb.GatewayError, match="/devices"):
        await _run(FakeGateway(fail={"/devices"}), radio=False)


async def test_basic_auth_header_on_legacy_gateway() -> None:
    seen: list[str | None] = []

    async def handler(request: web.Request) -> web.Response:
        seen.append(request.headers.get("Authorization"))
        return web.json_response(_doc(devices=[]))

    app = web.Application()
    app.router.add_get("/{tail:.*}", handler)
    server = TestServer(app)
    await server.start_server()
    try:
        url = f"http://{server.host}:{server.port}"
        async with gb.GatewayClient(url, "admin", "pw", True) as client:
            await client.get("/devices")
    finally:
        await server.close()
    assert seen == ["Basic YWRtaW46cHc="]


def test_mask_secrets_keeps_parameter_keys() -> None:
    masked = gb.mask_secrets({"devices": _devices(), "system_info": {"setupCode": "1"}})
    text = json.dumps(masked)
    assert "SECRET" not in text
    assert masked["devices"][0]["configuration"]["parameters"][0]["key"] == "ledColor"
    assert masked["system_info"]["setupCode"] == gb.SECRET_MARK


def test_summary_has_no_ids_or_keys() -> None:
    backup = {
        "format": gb.FORMAT_NAME,
        "version": gb.FORMAT_VERSION,
        "created": "x",
        "radio": True,
        "devices": _devices()[:2],
        "states": {"states": []},
        "radio_reads": {ACTUATOR: {"configuration": {}, "linkTables": {}}},
        "calendars": {},
        "errors": [],
    }
    text = "\n".join(gb.summary(backup))
    assert ACTUATOR not in text and "SECRET" not in text
    assert "1 von 1 Aktoren vollständig" in text


def test_plain_file_round_trip_and_private_mode(tmp_path: Path) -> None:
    backup = {"format": gb.FORMAT_NAME, "version": 1, "devices": []}
    target = tmp_path / "b.json"
    gb.write_private(target, gb.encode_file(backup, encrypt=False))
    assert gb.decode_file(target.read_bytes()) == backup
    if sys.platform != "win32":
        assert target.stat().st_mode & 0o077 == 0


def test_decode_rejects_foreign_files() -> None:
    with pytest.raises(gb.GatewayError):
        gb.decode_file(b'{"format": "ha-integration-backup", "version": 1}')
    with pytest.raises(gb.GatewayError):
        gb.decode_file(b"garbage")


@pytest.mark.skipif(sys.platform == "win32", reason="DPAPI available")
def test_encryption_refused_without_dpapi() -> None:
    with pytest.raises(gb.GatewayError, match="Windows"):
        gb.encode_file({"format": gb.FORMAT_NAME}, encrypt=True)


@pytest.mark.parametrize(
    "url",
    [
        "ftp://192.0.2.1",
        "http://user:pw@192.0.2.1:8080",
        "http://192.0.2.1:8080/devices",
        "http://192.0.2.1:8080?x=1",
        "192.0.2.1",
    ],
)
def test_check_url_rejects(url: str) -> None:
    with pytest.raises(gb.GatewayError):
        gb.check_url(url)


def test_check_url_accepts_plain_address() -> None:
    assert gb.check_url("http://192.0.2.1:8080/") == "http://192.0.2.1:8080"


def test_https_never_disables_certificate_checks() -> None:
    pin = gb.tls_option("https://192.0.2.1", "ab" * 32, None)
    assert pin is not False and not isinstance(pin, bool)
    context = gb.tls_option("https://192.0.2.1", None, None)
    assert context.verify_mode.name == "CERT_REQUIRED"  # type: ignore[union-attr]
    with pytest.raises(gb.GatewayError):
        gb.tls_option("https://192.0.2.1", "zz", None)
