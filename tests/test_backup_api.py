"""The backup page's WebSocket commands and file views over a real connection."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any
from unittest.mock import patch

import aiohttp
import pytest
from homeassistant.auth.models import User
from homeassistant.core import HomeAssistant

from custom_components.opus_greennet.config_backup import api
from custom_components.opus_greennet.config_backup.errors import JobError
from custom_components.opus_greennet.config_backup.manager import BackupManager
from custom_components.opus_greennet.config_backup.store import encrypt
from tests.fake_gateway import FakeGateway, device_object
from tests.ha_helpers import setup_bridge
from tests.test_config_backup import DEVICE, MINIMAL, PASSWORD, _finish, admin

__all__ = ["admin"]

type Call = Callable[..., Awaitable[dict[str, Any]]]

UNKNOWN_ID = "ha-20260101-000000-abcd"


class _Browser:
    """One signed-in user with the page open."""

    def __init__(self, session: aiohttp.ClientSession, url: str, token: str) -> None:
        self.session = session
        self.url = url
        self.token = token
        self.headers = {"Authorization": f"Bearer {token}"}

    @asynccontextmanager
    async def connect(self) -> AsyncIterator[Call]:
        """Open a WebSocket connection and return a function to send commands."""
        async with self.session.ws_connect(f"{self.url}/api/websocket") as ws:
            assert (await ws.receive_json())["type"] == "auth_required"
            await ws.send_json({"type": "auth", "access_token": self.token})
            assert (await ws.receive_json())["type"] == "auth_ok"
            number = 0

            async def call(name: str | None = None, /, **fields: Any) -> dict[str, Any]:
                """Send a command, or only wait for the next message."""
                nonlocal number
                if name is not None:
                    number += 1
                    await ws.send_json(
                        {"id": number, "type": f"{api.PREFIX}/{name}", **fields}
                    )
                answer: dict[str, Any] = await ws.receive_json(timeout=10)
                return answer

            yield call


type Login = Callable[[User], Awaitable[_Browser]]


@pytest.fixture
async def manager(hass: HomeAssistant, admin: User) -> BackupManager:  # noqa: F811
    """Register the commands and views and open Home Assistant's port."""
    manager = BackupManager(hass)
    api.async_register_api(hass, manager)
    await hass.http.start()
    return manager


@pytest.fixture
async def login(hass: HomeAssistant, manager: BackupManager) -> AsyncIterator[Login]:
    """Sign users in like the browser does."""
    async with aiohttp.ClientSession() as session:

        async def sign_in(user: User) -> _Browser:
            refresh = await hass.auth.async_create_refresh_token(
                user,
                client_id="http://localhost/",
                access_token_expiration=timedelta(minutes=5),
            )
            return _Browser(
                session,
                f"http://127.0.0.1:{hass.http.server_port}",
                hass.auth.async_create_access_token(refresh),
            )

        yield sign_in
    await hass.http.stop()


async def test_the_page_saves_compares_restores_and_deletes(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    manager: BackupManager,
    login: Login,
) -> None:
    """Every command for the Home Assistant side works over the connection."""
    await setup_bridge(hass, gateway)
    browser = await login(admin)
    async with browser.connect() as call:
        info = (await call("info"))["result"]
        assert [g["loaded"] for g in info["gateways"]] == [True]
        assert info["backups"] == []

        job_id = (await call("create", skip=["dashboards"]))["result"]
        job = await _finish(manager)
        assert (job["id"], job["state"]) == (job_id, "done"), job
        backup_id = job["result"]["backup_id"]
        contents = (await call("show", backup_id=backup_id))["result"]["contents"]
        assert contents["Gateways"]

        assert (await call("compare", backup_id=backup_id))["success"]
        assert (await _finish(manager))["result"]["sections"] == {}

        check = await call("restore", backup_id=backup_id, apply=False)
        assert (await _finish(manager))["kind"] == "check"
        again = await call(
            "restore", backup_id=backup_id, apply=True, check_id=check["result"]
        )
        assert again["success"]
        job = await _finish(manager)
        assert (job["kind"], job["state"]) == ("restore", "done"), job

        forget = {"backup_id": backup_id, "devices": ["0511A001"]}
        assert (await call("open_forget", **forget))["success"]
        assert (await call("delete", backup_id=backup_id))["success"]
        error = (await call("show", backup_id=backup_id))["error"]
        assert error == {
            "code": "backup_error",
            "message": "The backup no longer exists.",
        }


async def test_the_page_saves_and_writes_back_the_gateway(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    manager: BackupManager,
    login: Login,
) -> None:
    """Every command for the gateway side works over the connection."""
    gateway.devices = [device_object(DEVICE, "D2-01-0E", friendly_id="Before")]
    entry = await setup_bridge(hass, gateway)
    browser = await login(admin)
    async with browser.connect() as call:
        created = await call(
            "gateway_create", entry_id=entry.entry_id, password=PASSWORD
        )
        assert created["success"], created
        backup_id = (await _finish(manager))["result"]["backup_id"]
        shown = await call("gateway_show", backup_id=backup_id, password=PASSWORD)
        assert [d["name"] for d in shown["result"]["devices"]] == ["Before"]
        info = (await call("info"))["result"]
        assert [(g["loaded"], g["available"]) for g in info["gateways"]] == [
            (True, True)
        ]
        assert [b["id"] for b in info["backups"]] == [backup_id]
        wrong = await call("gateway_show", backup_id=backup_id, password="x" * 12)
        assert "Wrong password" in wrong["error"]["message"]

        gateway.devices[0]["friendlyId"] = "After"
        check = await call(
            "gateway_check",
            entry_id=entry.entry_id,
            backup_id=backup_id,
            password=PASSWORD,
            devices=[DEVICE],
        )
        (plan,) = (await _finish(manager))["result"]["devices"]
        assert plan["changes"] == ["Name: After → Before"]
        assert (await call("gateway_restore", check_id=check["result"]))["success"]
        (result,) = (await _finish(manager))["result"]["devices"]
        assert result["errors"] == []
        assert gateway.devices[0]["friendlyId"] == "Before"


async def test_everything_is_backed_up_in_one_job(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    manager: BackupManager,
    login: Login,
) -> None:
    """One command saves Home Assistant and the gateway, without asking by radio."""
    gateway.devices = [device_object(DEVICE, "D2-01-0E", friendly_id="Before")]
    entry = await setup_bridge(hass, gateway)
    async with (await login(admin)).connect() as call:
        # The gateway holds keys, so nothing starts without the password.
        assert not (await call("create_all"))["success"]
        assert manager.job is None
        await manager.async_key_set(PASSWORD)

        job_id = (await call("create_all", skip=["dashboards"]))["result"]
        job = await _finish(manager)
        assert (job["id"], job["kind"], job["state"]) == (job_id, "create_all", "done")
        assert job["result"]["failed"] == []
        # Everything stands below the heading of its part.
        headings = [line for line in job["lines"] if not line.startswith("  ")]
        assert headings == ["== Home Assistant", f"== {entry.title}"]
        kinds = sorted(b["kind"] for b in (await call("info"))["result"]["backups"])
        assert kinds == ["gateway", "ha"]
        assert not any("refresh" in str(query) for query in gateway.request_queries)

        # The gateway is gone: Home Assistant is saved all the same.
        assert await hass.config_entries.async_unload(entry.entry_id)
        assert (await call("create_all"))["success"]
        job = await _finish(manager)
        assert (job["state"], job["result"]["failed"]) == ("done", [entry.title])
        assert job["result"]["outcome"] == "incomplete"
        kinds = sorted(b["kind"] for b in (await call("info"))["result"]["backups"])
        assert kinds == ["gateway", "ha", "ha"]


@pytest.mark.parametrize("error", [JobError("No room"), ValueError("a bug")])
async def test_one_part_that_fails_leaves_the_other(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    manager: BackupManager,
    error: Exception,
) -> None:
    """Even an unexpected error keeps the gateway backup; only if all fail it is one."""
    gateway.devices = [device_object(DEVICE, "D2-01-0E", friendly_id="Before")]
    entry = await setup_bridge(hass, gateway)
    await manager.async_key_set(PASSWORD)

    async def broken(_: object) -> dict[str, object]:
        raise error

    def start() -> None:
        manager.async_create_all(admin, key, everything=False, skip=[])

    key = await manager.async_backup_key()
    with patch.object(manager, "_ha_work", return_value=broken):
        start()
        job = await _finish(manager)
        assert (job["state"], job["result"]["failed"]) == ("done", ["Home Assistant"])
        assert [b["kind"] for b in manager.store.describe_all()] == ["gateway"]

        assert await hass.config_entries.async_unload(entry.entry_id)
        start()
        job = await _finish(manager)
    assert job["state"] == "failed"
    assert job["error"] == "Nothing could be backed up, see the log."


async def test_a_note_of_one_part_is_passed_on(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    manager: BackupManager,
) -> None:
    """A backup with a note is no plain success, on its own as with the others."""
    entry = await setup_bridge(hass, gateway)
    await manager.async_key_set(PASSWORD)

    async def fine(_: object) -> dict[str, object]:
        return {"warnings": []}

    async def noted(_: object) -> dict[str, object]:
        return {"outcome": "note"}

    key = await manager.async_backup_key()
    with (
        patch.object(manager, "_ha_work", return_value=fine),
        patch.object(manager, "_gateway_work", return_value=noted),
    ):
        manager.async_create_all(admin, key, everything=False, skip=[])
        job = await _finish(manager)
    assert job["result"] == {
        "failed": [],
        "noted": [],
        "hints": [entry.title],
        "outcome": "note",
    }


async def test_the_page_replaces_an_actuator(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    manager: BackupManager,
    login: Login,
) -> None:
    """Choosing, checking and replacing work over the connection."""
    links = {"linkTables": {"inbound": [], "outbound": []}}
    gateway.devices = [device_object(DEVICE, "D2-01-0E", friendly_id="Before", **links)]
    entry = await setup_bridge(hass, gateway)
    manager.async_gateway_create(entry.entry_id, PASSWORD, radio=False)
    fields = {
        "entry_id": entry.entry_id,
        "backup_id": (await _finish(manager))["result"]["backup_id"],
        "password": PASSWORD,
        "device": DEVICE,
    }
    new = "0511A002"
    gateway.devices = [device_object(new, "D2-01-0E", friendly_id="Fresh", **links)]
    browser = await login(admin)
    async with browser.connect() as call:
        found = await call("replace_candidates", **fields)
        assert [(d["id"], d["known"]) for d in found["result"]] == [(new, False)]
        assert (await call("replace_check", **fields))["success"] is False
        check = await call(
            "replace_check", **fields, replacement=new, entities=False, language="de"
        )
        result = (await _finish(manager))["result"]
        assert result["devices"][0]["changes"] == ["Name: Fresh → Before"]
        assert result["home"] is None
        assert (await call("gateway_restore", check_id=check["result"]))["success"]
        assert (await _finish(manager))["result"]["devices"][0]["errors"] == []
    assert gateway.devices[0]["friendlyId"] == "Before"


async def test_the_page_follows_a_job_without_repeating_lines(
    admin: User,  # noqa: F811
    manager: BackupManager,
    login: Login,
) -> None:
    """A reopened page gets everything so far, an open one only what is new."""
    go_on = asyncio.Event()

    async def work(say: Callable[[str], None]) -> dict[str, Any]:
        say("one\ntwo")
        await go_on.wait()
        say("three")
        return {}

    browser = await login(admin)
    async with browser.connect() as call:
        # Nothing has run yet: the page is told so, and the job comes later.
        assert (await call("subscribe"))["type"] == "result"
        assert (await call())["event"] is None
        job_id = manager._start("create", work)
        event = (await call())["event"]
        assert (event["id"], event["state"]) == (job_id, "running")
        assert (event["first_line"], event["lines"]) == (0, ["one", "two"])

        async with browser.connect() as second:
            assert (await second("subscribe"))["type"] == "result"
            assert (await second())["event"]["lines"] == ["one", "two"]
        go_on.set()
        event = (await call())["event"]
        assert (event["first_line"], event["lines"]) == (2, ["three"])
        assert event["state"] == "done"

        # The next job starts from its own first line.
        manager._start("create", work)
        event = (await call())["event"]
        assert (event["first_line"], event["lines"]) == (0, ["one", "two", "three"])
    async with asyncio.timeout(5):
        while manager._listeners:
            await asyncio.sleep(0.01)


async def test_a_backup_file_can_be_taken_out_and_put_back(
    admin: User,  # noqa: F811
    manager: BackupManager,
    login: Login,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Upload and download carry the same bytes; other files are refused."""
    browser = await login(admin)
    url, headers = browser.url + api.VIEW_URL, browser.headers
    data = json.dumps(MINIMAL).encode()
    async with browser.session.post(url, data=data, headers=headers) as response:
        assert response.status == 200
        backup_id = (await response.json())["backup_id"]
    async with browser.session.get(f"{url}/{backup_id}", headers=headers) as response:
        assert response.status == 200
        assert await response.read() == data
        assert response.headers["Content-Disposition"] == (
            f'attachment; filename="opus-{backup_id}.json"'
        )
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Content-Type-Options"] == "nosniff"

    # The name tells when an uploaded backup was made.
    named = f"{url}?name=opus-gateway-20250102-030405-abcd.ogwp"
    encrypted = encrypt(b"{}", PASSWORD)
    async with browser.session.post(named, data=encrypted, headers=headers) as response:
        old_id = (await response.json())["backup_id"]
    assert old_id.startswith("gateway-20250102-030405-")

    for language, message in (("en", "no longer exists"), ("de", "nicht mehr")):
        async with browser.session.get(
            f"{url}/{UNKNOWN_ID}?language={language}", headers=headers
        ) as response:
            assert response.status == 404
            assert message in (await response.json())["message"]
    async with browser.session.post(url, data=b"{}", headers=headers) as response:
        assert response.status == 400
        assert "not an OPUS backup" in (await response.json())["message"]
    monkeypatch.setattr(api, "MAX_FILE_BYTES", len(data) - 1)
    async with browser.session.post(url, data=data, headers=headers) as response:
        assert response.status == 413
        assert "too large" in (await response.json())["message"]
    assert [b["id"] for b in manager.store.describe_all()] == [backup_id, old_id]


async def test_only_administrators_reach_the_backups(
    hass: HomeAssistant, manager: BackupManager, login: Login
) -> None:
    """Neither a command nor a file is open to other users or without a token."""
    backup_id = await manager.async_import(json.dumps(MINIMAL).encode())
    guest = await hass.auth.async_create_user("Guest", group_ids=["system-users"])
    browser = await login(guest)
    async with browser.connect() as call:
        for name, fields in (
            ("info", {}),
            ("create", {}),
            ("create_all", {}),
            ("show", {"backup_id": backup_id}),
            ("compare", {"backup_id": backup_id}),
            ("restore", {"backup_id": backup_id, "apply": True}),
            ("delete", {"backup_id": backup_id}),
            ("open_forget", {"backup_id": backup_id, "devices": []}),
            ("gateway_create", {"entry_id": "x", "password": PASSWORD}),
            ("gateway_show", {"backup_id": backup_id, "password": PASSWORD}),
            (
                "gateway_check",
                {
                    "entry_id": "x",
                    "backup_id": backup_id,
                    "password": PASSWORD,
                    "devices": [DEVICE],
                },
            ),
            ("gateway_restore", {"check_id": "x"}),
            ("subscribe", {}),
        ):
            answer = await call(name, **fields)
            assert answer["error"]["code"] == "unauthorized", name
    url = browser.url + api.VIEW_URL
    for headers in (browser.headers, {}):
        async with browser.session.get(
            f"{url}/{backup_id}", headers=headers
        ) as response:
            assert response.status == 401
        async with browser.session.post(
            url, data=json.dumps(MINIMAL), headers=headers
        ) as response:
            assert response.status == 401
    assert [b["id"] for b in manager.store.describe_all()] == [backup_id]
    assert manager.job is None


async def test_a_user_who_is_no_administrator_any_more_gets_no_more_lines(
    hass: HomeAssistant,
    admin: User,  # noqa: F811
    manager: BackupManager,
    login: Login,
) -> None:
    async def work(say: Callable[[str], None]) -> dict[str, Any]:
        say("one")
        return {}

    former = await hass.auth.async_create_user("Former", group_ids=["system-admin"])
    browser = await login(former)
    async with browser.connect() as call:
        assert (await call("subscribe"))["type"] == "result"
        assert (await call())["event"] is None
        await hass.auth.async_update_user(former, group_ids=["system-users"])
        manager._start("create", work)
        await _finish(manager)
        async with asyncio.timeout(1):
            while manager._listeners:
                await asyncio.sleep(0.01)
        # Nothing was sent: the next message is the answer to this.
        assert (await call("info"))["error"]["code"] == "unauthorized"
