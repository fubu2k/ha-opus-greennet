"""The assistant for new actuators: nothing is taken over or written unasked."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.auth.models import User
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.storage import Store

from custom_components.opus_greennet import coordinator as coordinator_module
from custom_components.opus_greennet.config_backup import device_setup
from custom_components.opus_greennet.config_backup.device_setup import (
    DeviceSetup,
    rate,
)
from custom_components.opus_greennet.config_backup.manager import (
    BackupManager,
    JobError,
)
from custom_components.opus_greennet.const import CONF_ALLOW_SETTING_WRITES
from tests.fake_gateway import FakeGateway, telegram
from tests.ha_helpers import wait_until
from tests.test_backup_api import Login, login, manager
from tests.test_backup_settings_copy import (
    BLIND,
    FIRST,
    OTHER,
    SECOND,
    SECRET,
    SOURCE,
    Setup,
    _actuator,
    _configuration,
    _error,
    _fixture,
    _result,
    _values,
    setup,
)
from tests.test_config_backup import admin

__all__ = ["admin", "login", "manager", "setup"]

NEW, NEIGHBOUR = "0511B0AA", "0511B0BB"
MODE = "/system/receiveMode"
SWITCH = ("D2-01-01", "004000000001")

type Wizard = tuple[DeviceSetup, str]


@pytest.fixture(autouse=True)
def _firmware(gateway: FakeGateway, monkeypatch: pytest.MonkeyPatch) -> None:
    """A firmware with learn mode, and no waiting for devices that stay silent."""
    gateway.system_info["version"] = "OPUS-GW v1.21.30"
    monkeypatch.setattr(device_setup, "QUESTION_PAUSE", 0)
    monkeypatch.setattr(device_setup, "ANSWER_SECONDS", 0.2)
    monkeypatch.setattr(device_setup, "LOOK_AGAIN_SECONDS", 0)


@pytest.fixture
def wizard(hass: HomeAssistant, setup: Setup) -> Wizard:  # noqa: F811
    jobs, entry = setup
    return DeviceSetup(hass, jobs), entry.entry_id


def _writes(gateway: FakeGateway) -> list[tuple[str, str, Any]]:
    return [request for request in gateway.requests if request[0] != "GET"]


def _find(gateway: FakeGateway, device_id: str, **fields: Any) -> dict[str, Any]:
    """Let the gateway find a device that is not taken over yet."""
    device = _actuator(device_id, *SWITCH, f"found_{device_id}") | {
        "operable": False,
        "dbm": -60,
        **fields,
    }
    gateway.devices.append(device)
    gateway.responses[f"/devices/{device_id}/parameters"] = _fixture(
        "parameters_d2_01_01.json"
    )
    return device


def _device(hass: HomeAssistant, entry_id: str, device_id: str) -> Any:
    return next(
        (
            d
            for d in dr.async_entries_for_config_entry(dr.async_get(hass), entry_id)
            if any(i[1].endswith(f"_{device_id}") for i in d.identifiers)
        ),
        None,
    )


async def _taken(gateway: FakeGateway, wizard: Wizard, name: str = "Neu") -> None:
    helper, entry_id = wizard
    _find(gateway, NEW)
    assert await helper.async_take(entry_id, NEW, gateway_name=name) is None
    gateway.requests.clear()


async def _done(wizard: Wizard) -> list[str]:
    helper, entry_id = wizard
    (record,) = (await helper.async_state(entry_id))["setups"]
    return list(record["done"])


# -- learn in ------------------------------------------------------------------


async def test_what_learn_mode_finds_is_only_shown(
    hass: HomeAssistant, gateway: FakeGateway, wizard: Wizard
) -> None:
    """The neighbour's device stays out: nothing is sent for it."""
    helper, entry_id = wizard
    before = await helper.async_state(entry_id)
    assert before["learning"] is None and before["learn_supported"]
    assert not before["found"] and not before["setups"]
    assert {d["id"] for d in before["others"]} >= {SOURCE, FIRST, BLIND}
    assert "0511D001" not in {d["id"] for d in before["others"]}

    await helper.async_learn(entry_id, active=True)
    assert gateway.receive_mode == "learnMode"
    _find(gateway, NEW)
    _find(gateway, NEIGHBOUR)
    state = await helper.async_state(entry_id)
    assert 170 < state["learning"] <= 180
    assert [d["id"] for d in state["found"]] == [NEW, NEIGHBOUR]
    assert all(d["waiting"] and not d["in_home"] for d in state["found"])
    assert SECRET not in json.dumps(state)
    assert _writes(gateway) == [("POST", MODE, {"receiveMode": "learnMode"})]

    await helper.async_take(entry_id, NEW, gateway_name="Neu")
    assert gateway.receive_mode == "normalMode"
    assert gateway.requests_to("POST", f"/devices/{NEIGHBOUR}") == []
    state = await helper.async_state(entry_id)
    assert [d["id"] for d in state["found"]] == [NEIGHBOUR]
    assert [d["id"] for d in state["setups"]] == [NEW]
    await hass.async_block_till_done()
    assert _device(hass, entry_id, NEIGHBOUR) is None


async def test_a_device_the_gateway_took_over_itself_is_told_apart(
    gateway: FakeGateway, wizard: Wizard
) -> None:
    helper, entry_id = wizard
    await helper.async_learn(entry_id, active=True)
    _find(gateway, NEW, operable=True)
    (found,) = (await helper.async_state(entry_id))["found"]
    assert found["id"] == NEW and not found["waiting"]


@pytest.mark.parametrize("ends_itself", [True, False])
async def test_learn_mode_ends_without_the_page(
    hass: HomeAssistant,
    gateway: FakeGateway,
    wizard: Wizard,
    monkeypatch: pytest.MonkeyPatch,
    ends_itself: bool,
) -> None:
    """If the gateway does not end it after three minutes, this does."""
    for module in (coordinator_module, device_setup):
        monkeypatch.setattr(module, "LEARN_MODE_DURATION", timedelta(seconds=0.1))
    monkeypatch.setattr(device_setup, "LEARN_GRACE_SECONDS", 0.1)
    helper, entry_id = wizard
    await helper.async_learn(entry_id, active=True)
    if ends_itself:
        gateway.receive_mode = "normalMode"
    gateway.requests.clear()
    await wait_until(lambda: gateway.requests_to("GET", MODE))
    await hass.async_block_till_done()
    await wait_until(lambda: gateway.receive_mode == "normalMode")
    assert len(gateway.requests_to("POST", MODE)) == (0 if ends_itself else 1)
    assert (await helper.async_state(entry_id))["learning"] is None


async def test_starting_again_moves_the_end(
    hass: HomeAssistant, gateway: FakeGateway, wizard: Wizard
) -> None:
    """Only one look after it, and what was found stays new."""
    helper, entry_id = wizard
    await helper.async_learn(entry_id, active=True)
    _find(gateway, NEW, operable=True)
    await helper.async_learn(entry_id, active=True)
    assert len(helper._learn_end) == 1
    assert len((await helper.async_state(entry_id))["found"]) == 1
    await helper.async_learn(entry_id, active=False)
    assert gateway.receive_mode == "normalMode"
    assert (await helper.async_state(entry_id))["learning"] is None


async def test_learn_mode_that_cannot_be_started(
    hass: HomeAssistant,
    gateway: FakeGateway,
    wizard: Wizard,
    setup: Setup,  # noqa: F811
) -> None:
    helper, entry_id = wizard
    gateway.status[MODE] = 500
    with pytest.raises(JobError):
        await helper.async_learn(entry_id, active=True)
    # The gateway may have started it all the same.
    assert entry_id in helper._learn_end
    hass.config_entries.async_update_entry(
        setup[1], options={CONF_ALLOW_SETTING_WRITES: False}
    )
    await hass.async_block_till_done()
    gateway.requests.clear()
    with pytest.raises(JobError, match="Write access"):
        await helper.async_learn(entry_id, active=True)
    assert _writes(gateway) == []


async def test_a_refused_learn_mode_finds_nothing_later(
    gateway: FakeGateway, wizard: Wizard
) -> None:
    """What was found before stays, what is listed later is not new."""
    helper, entry_id = wizard
    await helper.async_learn(entry_id, active=True)
    _find(gateway, NEW, operable=True)
    await helper.async_learn(entry_id, active=False)
    gateway.status[MODE] = 403
    with pytest.raises(JobError):
        await helper.async_learn(entry_id, active=True)
    assert entry_id not in helper._learn_end
    gateway.status.clear()
    _find(gateway, NEIGHBOUR, operable=True)
    state = await helper.async_state(entry_id)
    assert [device["id"] for device in state["found"]] == [NEW]


async def test_a_learn_mode_that_was_never_asked_for_is_not_looked_after(
    hass: HomeAssistant,
    gateway: FakeGateway,
    wizard: Wizard,
    setup: Setup,  # noqa: F811
) -> None:
    """Write access is turned off while the start still waits."""
    helper, entry_id = wizard
    look = helper._async_present

    async def turned_off(*args: Any) -> Any:
        present = await look(*args)
        hass.config_entries.async_update_entry(
            setup[1], options={CONF_ALLOW_SETTING_WRITES: False}
        )
        return present

    with (
        patch.object(helper, "_async_present", turned_off),
        pytest.raises(JobError),
    ):
        await helper.async_learn(entry_id, active=True)
    assert not _writes(gateway)
    # Somebody else may start learn mode now: it is not ours to end.
    assert entry_id not in helper._learn_end
    assert entry_id not in helper._known


def _wait_short(monkeypatch: pytest.MonkeyPatch) -> None:
    for module in (coordinator_module, device_setup):
        monkeypatch.setattr(module, "LEARN_MODE_DURATION", timedelta(seconds=0.1))
    monkeypatch.setattr(device_setup, "LEARN_GRACE_SECONDS", 0.1)


@pytest.mark.parametrize("by_hand", [True, False])
async def test_learn_mode_ends_also_without_write_access(
    hass: HomeAssistant,
    gateway: FakeGateway,
    wizard: Wizard,
    setup: Setup,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    by_hand: bool,
) -> None:
    """Write access was turned off meanwhile; what was started here still ends."""
    if not by_hand:
        _wait_short(monkeypatch)
    helper, entry_id = wizard
    await helper.async_learn(entry_id, active=True)
    hass.config_entries.async_update_entry(
        setup[1], options={CONF_ALLOW_SETTING_WRITES: False}
    )
    if by_hand:
        await helper.async_learn(entry_id, active=False)
        assert gateway.receive_mode == "normalMode"
        # Learn mode that was started elsewhere is not ours to end.
        with pytest.raises(JobError, match="Write access"):
            await helper.async_learn(entry_id, active=False)
    else:
        await wait_until(lambda: gateway.receive_mode == "normalMode")


async def test_learn_mode_ends_after_a_reload(
    hass: HomeAssistant,
    gateway: FakeGateway,
    wizard: Wizard,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    helper, entry_id = wizard
    _wait_short(monkeypatch)
    monkeypatch.setattr(device_setup, "LEARN_GRACE_SECONDS", 1)
    await helper.async_learn(entry_id, active=True)
    assert await hass.config_entries.async_reload(entry_id)
    assert gateway.receive_mode == "learnMode"
    await wait_until(lambda: gateway.receive_mode == "normalMode")
    await wait_until(lambda: entry_id not in helper._known)


async def test_a_removed_gateway_is_not_looked_after(
    hass: HomeAssistant,
    gateway: FakeGateway,
    wizard: Wizard,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Neither its learn mode nor its open devices."""
    helper, entry_id = wizard
    await _taken(gateway, wizard)
    assert await helper.async_count() == 1
    _wait_short(monkeypatch)
    await helper.async_learn(entry_id, active=True)
    await hass.config_entries.async_remove(entry_id)
    await wait_until(lambda: entry_id not in helper._known)
    assert helper._learn_end == {}
    assert await helper.async_count() == 0


async def test_learn_mode_started_elsewhere_is_looked_after_later(
    hass: HomeAssistant,
    gateway: FakeGateway,
    wizard: Wizard,
    setup: Setup,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Also if that happens just while the gateway is asked."""
    helper, entry_id = wizard
    coordinator = setup[1].runtime_data.coordinator
    _wait_short(monkeypatch)
    await helper.async_learn(entry_id, active=True)
    monkeypatch.setattr(coordinator_module, "LEARN_MODE_DURATION", timedelta(seconds=1))
    started = False

    async def press(method: str, path: str, body: Any) -> None:
        nonlocal started
        if (method, path) == ("GET", MODE) and not started:
            started = True
            await coordinator.async_set_learn_mode(True)

    gateway.on_request = press
    await wait_until(lambda: started and entry_id in helper._learn_end)
    assert gateway.receive_mode == "learnMode"
    assert coordinator.learn_mode_ends_at is not None
    await wait_until(lambda: gateway.receive_mode == "normalMode")
    await wait_until(lambda: entry_id not in helper._known)


async def test_a_second_round_keeps_what_the_first_one_found(
    gateway: FakeGateway, wizard: Wizard
) -> None:
    helper, entry_id = wizard
    await helper.async_learn(entry_id, active=True)
    _find(gateway, NEW, operable=True)
    await helper.async_learn(entry_id, active=False)
    await helper.async_learn(entry_id, active=True)
    _find(gateway, NEIGHBOUR, operable=True)
    for _ in range(2):
        state = await helper.async_state(entry_id)
        assert {d["id"] for d in state["found"]} == {NEW, NEIGHBOUR}
        await helper.async_learn(entry_id, active=False)


async def test_what_was_found_is_settled_when_the_gateway_answers_again(
    gateway: FakeGateway, wizard: Wizard, monkeypatch: pytest.MonkeyPatch
) -> None:
    helper, entry_id = wizard
    _wait_short(monkeypatch)
    await helper.async_learn(entry_id, active=True)
    gateway.status["/devices"] = 500
    await helper.async_learn(entry_id, active=False)
    assert entry_id in helper._known and entry_id in helper._learn_end
    del gateway.status["/devices"]
    await wait_until(lambda: entry_id not in helper._known)


# -- name and room -------------------------------------------------------------


async def test_the_name_in_home_assistant_outlives_a_new_one_at_the_gateway(
    hass: HomeAssistant, gateway: FakeGateway, wizard: Wizard
) -> None:
    """Both were the same; only the one at the gateway changes."""
    helper, entry_id = wizard
    name = _device(hass, entry_id, FIRST).name
    await helper.async_take(entry_id, FIRST, gateway_name="Eins-Bad", name=name)
    assert await hass.config_entries.async_reload(entry_id)
    await hass.async_block_till_done()
    device = _device(hass, entry_id, FIRST)
    assert device.name == "Eins-Bad" and device.name_by_user == name


async def test_a_takeover_that_is_still_going_on_keeps_name_and_room(
    hass: HomeAssistant, gateway: FakeGateway, wizard: Wizard
) -> None:
    """The answer is lost, and the device is read in only later."""
    helper, entry_id = wizard
    device = _find(gateway, NEW)
    gateway.drop_connection.add(f"/devices/{NEW}")
    note = await helper.async_take(
        entry_id, NEW, gateway_name="Neu", name="Lampe", new_area="Bad"
    )
    assert note is not None and "unknown" in note
    assert await _done(wizard) == []
    device.update(operable=True, friendlyId="Neu")
    await gateway.push(gateway.devices_document())
    await wait_until(
        lambda: (d := _device(hass, entry_id, NEW)) and d.name_by_user == "Lampe"
    )
    assert _device(hass, entry_id, NEW).area_id is not None


async def test_waiting_for_a_device_does_not_write_the_file(
    gateway: FakeGateway, wizard: Wizard, monkeypatch: pytest.MonkeyPatch
) -> None:
    helper, entry_id = wizard
    _find(gateway, NEW)
    gateway.responses[f"/devices/{NEW}"] = {"header": {"httpStatus": 200}}
    await helper.async_take(entry_id, NEW, gateway_name="Neu", name="Lampe")
    saves: list[Any] = []

    async def save(data: Any) -> None:
        saves.append(data)

    monkeypatch.setattr(helper._store, "async_save", save)
    await helper.async_state(entry_id)
    assert saves == []


async def test_a_found_device_gets_name_and_room_at_once(
    hass: HomeAssistant, gateway: FakeGateway, wizard: Wizard
) -> None:
    """One request to the gateway; the room is an area of Home Assistant."""
    helper, entry_id = wizard
    _find(gateway, NEW)
    note = await helper.async_take(
        entry_id,
        NEW.lower(),
        gateway_name="Steckdose-Kueche",
        name=" Steckdose  Küche ",
        new_area="Küche",
    )
    assert note is None
    assert _writes(gateway) == [
        (
            "POST",
            f"/devices/{NEW}",
            {
                "device": {
                    "operable": True,
                    "friendlyId": "Steckdose-Kueche",
                    "deviceId": NEW,
                }
            },
        )
    ]
    await wait_until(lambda: _device(hass, entry_id, NEW))
    await hass.async_block_till_done()
    device = _device(hass, entry_id, NEW)
    assert device.name_by_user == "Steckdose Küche"
    area = ar.async_get(hass).async_get_area_by_name("Küche")
    assert area is not None and device.area_id == area.id
    (record,) = (await helper.async_state(entry_id))["setups"]
    assert record["done"] == ["name"] and record["name"] == "Steckdose Küche"
    assert record["area"] == "Küche"


async def test_naming_can_be_left_for_later(
    gateway: FakeGateway, wizard: Wizard
) -> None:
    """The gateway needs a name: its own one, or the ID if that is taken."""
    helper, entry_id = wizard
    _find(gateway, NEW)
    _find(gateway, NEIGHBOUR, friendlyId="eins")
    await helper.async_take(entry_id, NEW)
    await helper.async_take(entry_id, NEIGHBOUR)
    sent = [body["device"]["friendlyId"] for _, _, body in _writes(gateway)]
    assert sent == [f"found_{NEW}", NEIGHBOUR]
    state = await helper.async_state(entry_id)
    assert [d["done"] for d in state["setups"]] == [[], []]

    # An actuator that is there already is only noted.
    gateway.requests.clear()
    await helper.async_take(entry_id, FIRST)
    assert _writes(gateway) == []
    await helper.async_take(entry_id, FIRST, gateway_name="Eins-neu", name="Eins")
    assert _writes(gateway) == [
        (
            "POST",
            f"/devices/{FIRST}",
            {"device": {"friendlyId": "Eins-neu", "deviceId": FIRST}},
        )
    ]


async def test_names_the_gateway_would_refuse_are_not_sent(
    gateway: FakeGateway, wizard: Wizard
) -> None:
    helper, entry_id = wizard
    _find(gateway, NEW)
    for name, text in (
        ("", "up to 60"),
        ("mit Leerzeichen", "up to 60"),
        ("x" * 61, "up to 60"),
        ("Küche", "up to 60"),
        ("EINS", "already named"),
    ):
        with pytest.raises(JobError, match=text):
            await helper.async_take(entry_id, NEW, gateway_name=name)
    with pytest.raises(JobError, match="area no longer"):
        await helper.async_take(entry_id, NEW, gateway_name="Neu", area_id="weg")
    with pytest.raises(JobError, match="did not return the requested"):
        await helper.async_take(entry_id, "0511FFFF", gateway_name="Neu")
    assert _writes(gateway) == []
    assert (await helper.async_state(entry_id))["setups"] == []


async def test_a_refused_device_is_not_noted(
    gateway: FakeGateway, wizard: Wizard
) -> None:
    """It is asked for once, and the page says why it failed."""
    helper, entry_id = wizard
    _find(gateway, NEW)
    gateway.status[f"/devices/{NEW}"] = 400
    with pytest.raises(JobError, match="did not take it over"):
        await helper.async_take(entry_id, NEW, gateway_name="Neu")
    assert len(_writes(gateway)) == 1
    state = await helper.async_state(entry_id)
    assert state["setups"] == [] and [d["id"] for d in state["found"]] == [NEW]


async def test_an_unclear_answer_is_looked_up(
    gateway: FakeGateway, wizard: Wizard
) -> None:
    """The answer is an error, but the gateway did it: no second request."""
    helper, entry_id = wizard
    device = _find(gateway, NEW)

    async def arrived(method: str, path: str, body: Any) -> None:
        if method == "POST" and path == f"/devices/{NEW}":
            device.update(body["device"])

    gateway.on_request = arrived
    gateway.status[f"/devices/{NEW}"] = 500
    assert await helper.async_take(entry_id, NEW, gateway_name="Neu") is None
    assert len(_writes(gateway)) == 1
    assert await _done(wizard) == ["name"]


async def test_the_gateway_takes_its_time_or_keeps_the_name(
    hass: HomeAssistant, gateway: FakeGateway, wizard: Wizard
) -> None:
    """Name and room wait until Home Assistant has the device, also if finished."""
    helper, entry_id = wizard
    device = _find(gateway, NEW)
    ok = {"header": {"httpStatus": 200}}
    gateway.responses[f"/devices/{NEW}"] = ok
    note = await helper.async_take(
        entry_id, NEW, gateway_name="Neu", name="Neue Lampe", new_area="Bad"
    )
    assert note is not None and "still reading in" in note
    await helper.async_finish(entry_id, NEW)
    assert (await helper.async_state(entry_id))["setups"] == []
    device.update(operable=True, friendlyId="Neu")
    await gateway.push(gateway.devices_document())
    await wait_until(
        lambda: (d := _device(hass, entry_id, NEW)) and d.name_by_user == "Neue Lampe"
    )
    await hass.async_block_till_done()
    assert helper._data == {}

    other = _find(gateway, NEIGHBOUR, friendlyId="alt")
    gateway.responses[f"/devices/{NEIGHBOUR}"] = ok

    async def only_operable(method: str, path: str, body: Any) -> None:
        if method == "POST" and path == f"/devices/{NEIGHBOUR}":
            other["operable"] = True

    gateway.on_request = only_operable
    note = await helper.async_take(entry_id, NEIGHBOUR, gateway_name="Neu-2")
    assert note is not None and "kept its old name" in note
    assert await _done(wizard) == []
    # The name in Home Assistant does not depend on it.
    await wait_until(
        lambda: (d := _device(hass, entry_id, NEIGHBOUR)) and d.name_by_user == "Neu-2"
    )


async def test_a_device_that_was_taken_over_is_no_stranger(
    gateway: FakeGateway, wizard: Wizard
) -> None:
    """Finished, it is not listed as one the gateway took over by itself."""
    helper, entry_id = wizard
    await helper.async_learn(entry_id, active=True)
    _find(gateway, NEW)
    await helper.async_take(entry_id, NEW, gateway_name="Neu")
    # Learn mode has ended, so nobody has to look after it any more.
    assert helper._learn_end == {}
    await helper.async_finish(entry_id, NEW)
    state = await helper.async_state(entry_id)
    assert state["found"] == [] and NEW in {d["id"] for d in state["others"]}


@pytest.mark.parametrize("by_hand", [True, False])
async def test_a_device_from_after_learn_mode_is_no_find(
    hass: HomeAssistant,
    gateway: FakeGateway,
    wizard: Wizard,
    monkeypatch: pytest.MonkeyPatch,
    by_hand: bool,
) -> None:
    """One the gateway took over in learn mode stays marked, a later one is not."""
    if not by_hand:
        for module in (coordinator_module, device_setup):
            monkeypatch.setattr(module, "LEARN_MODE_DURATION", timedelta(seconds=0.1))
        monkeypatch.setattr(device_setup, "LEARN_GRACE_SECONDS", 0.1)
    helper, entry_id = wizard
    await helper.async_learn(entry_id, active=True)
    _find(gateway, NEW, operable=True)
    if by_hand:
        await helper.async_learn(entry_id, active=False)
    else:
        await wait_until(lambda: entry_id not in helper._known)
    _find(gateway, NEIGHBOUR, operable=True)
    state = await helper.async_state(entry_id)
    assert [d["id"] for d in state["found"]] == [NEW]
    assert NEIGHBOUR in {d["id"] for d in state["others"]}


async def test_name_and_room_survive_a_restart(
    hass: HomeAssistant,
    gateway: FakeGateway,
    wizard: Wizard,
    setup: Setup,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The device comes after it, and nobody opens the page."""
    helper, entry_id = wizard
    device = _find(gateway, NEW)
    gateway.responses[f"/devices/{NEW}"] = {"header": {"httpStatus": 200}}
    await helper.async_take(entry_id, NEW, gateway_name="Neu", name="Neue Lampe")
    (shown,) = (await helper.async_state(entry_id))["setups"]
    assert shown["waiting"] and shown["name"] == "Neue Lampe"
    # Taking it over again is possible while it waits.
    await helper.async_take(entry_id, NEW, gateway_name="Neu", name="Lampe")
    assert len(gateway.requests_to("POST", f"/devices/{NEW}")) == 2

    # As in Home Assistant 2027.10, which takes the old list of entries away.
    owner = next(c for c in dr.DeviceEntry.__mro__ if "config_entries" in vars(c))
    monkeypatch.delattr(owner, "config_entries")
    helper._device_added = lambda event: None  # type: ignore[method-assign]
    helper._data = {}
    DeviceSetup(hass, setup[0])
    device.update(operable=True, friendlyId="Neu")
    await gateway.push(gateway.devices_document())
    await wait_until(
        lambda: (d := _device(hass, entry_id, NEW)) and d.name_by_user == "Lampe"
    )


async def test_no_room_takes_the_room_away(
    hass: HomeAssistant, gateway: FakeGateway, wizard: Wizard
) -> None:
    helper, entry_id = wizard
    await helper.async_take(entry_id, FIRST, gateway_name="Eins", new_area="Bad")
    assert _device(hass, entry_id, FIRST).area_id is not None
    await helper.async_take(entry_id, FIRST, gateway_name="Eins")
    assert _device(hass, entry_id, FIRST).area_id is not None
    await helper.async_take(entry_id, FIRST, gateway_name="Eins", no_area=True)
    assert _device(hass, entry_id, FIRST).area_id is None
    assert _writes(gateway) == []


async def test_a_gateway_that_falls_silent_after_the_request(
    hass: HomeAssistant, gateway: FakeGateway, wizard: Wizard
) -> None:
    """Name and room are kept, and the step stays open."""
    helper, entry_id = wizard
    _find(gateway, NEW)

    async def silent(method: str, path: str, body: Any) -> None:
        if method == "POST":
            gateway.status["/devices"] = 500

    gateway.on_request = silent
    note = await helper.async_take(entry_id, NEW, gateway_name="Neu", name="Lampe")
    assert note is not None and "unknown" in note
    del gateway.status["/devices"]
    gateway.on_request = None
    await gateway.push(gateway.devices_document())
    await wait_until(
        lambda: (d := _device(hass, entry_id, NEW)) and d.name_by_user == "Lampe"
    )
    assert await _done(wizard) == []


# -- settings ------------------------------------------------------------------


async def test_what_is_still_open_keeps_the_step_open(
    gateway: FakeGateway,
    wizard: Wizard,
    setup: Setup,  # noqa: F811
) -> None:
    """Another value that arrives does not hide what never did."""
    helper, entry_id = wizard
    jobs, _ = setup
    await _taken(gateway, wizard)
    await helper.async_settings(entry_id, NEW)
    check_id = await helper.async_check(entry_id, NEW, parameters={"timer": 120})
    await _result(jobs)
    await helper.async_write(entry_id, NEW, check_id)
    await _result(jobs)
    assert await _done(wizard) == ["name", "settings"]
    (shown,) = (await helper.async_state(entry_id))["setups"]
    await jobs.open_copies.async_add(
        entry_id,
        {
            NEW: {
                "label": "Neu",
                "type": shown["type"],
                "eep": "D2-01-01",
                "parameters": {"timerLong": 60.0},
                "units": {},
            }
        },
    )
    check_id = await helper.async_check(entry_id, NEW, parameters={"timer": 180})
    await _result(jobs)
    await helper.async_write(entry_id, NEW, check_id)
    await _result(jobs)
    assert await _done(wizard) == ["name"]


async def test_a_template_is_checked_and_written(
    hass: HomeAssistant,
    gateway: FakeGateway,
    wizard: Wizard,
    setup: Setup,  # noqa: F811
) -> None:
    """Only this device, only after the check, and it can be undone."""
    helper, entry_id = wizard
    jobs, _ = setup
    read_id = jobs.async_copy_read(entry_id, SOURCE)
    await _result(jobs)
    template = await jobs.async_template_save(read_id, "Standard", ["timer"], None)
    await _taken(gateway, wizard)
    check_id = await helper.async_check(
        entry_id, NEW, template_id=template, settings=["timer"]
    )
    check = await _result(jobs)
    assert [d["id"] for d in check["devices"]] == [NEW]
    assert _writes(gateway) == [] and await _done(wizard) == ["name"]
    with pytest.raises(JobError, match="check first"):
        await helper.async_write(entry_id, NEW, "other")

    await helper.async_write(entry_id, NEW, check_id)
    written = await _result(jobs)
    assert written["undo_id"]
    assert _values(gateway, NEW)["timer"] == 600.0
    assert {path for _, path, _ in _writes(gateway)} == {_configuration(NEW)}
    assert await _done(wizard) == ["name", "settings"]
    assert jobs.job is not None and jobs.job["setup"] == [entry_id, NEW]


async def test_settings_of_another_actuator_or_by_hand(
    gateway: FakeGateway,
    wizard: Wizard,
    setup: Setup,  # noqa: F811
) -> None:
    helper, entry_id = wizard
    jobs, _ = setup
    await _taken(gateway, wizard)
    read_id = await helper.async_read(entry_id, NEW, SOURCE)
    await _result(jobs)
    await helper.async_check(entry_id, NEW, read_id=read_id, settings=["timer"])
    (device,) = (await _result(jobs))["devices"]
    assert device["changes"] == ["Timer: 300.0 s → 600.0 s"]

    with pytest.raises(JobError, match="read the settings again"):
        await helper.async_check(entry_id, NEW, parameters={"timer": 120})
    settings = {s["key"]: s for s in await helper.async_settings(entry_id, NEW)}
    assert settings["timer"]["raw"] == 300.0 and settings["timer"]["range"]
    assert "remanCode" not in settings and SECRET not in json.dumps(settings)
    with pytest.raises(JobError):
        await helper.async_check(entry_id, NEW, parameters={"remanCode": "1"})
    check_id = await helper.async_check(entry_id, NEW, parameters={"timer": 120})
    await _result(jobs)
    await helper.async_write(entry_id, NEW, check_id)
    await _result(jobs)
    assert _values(gateway, NEW)["timer"] == 120.0
    assert await _done(wizard) == ["name", "settings"]


async def test_the_same_values_already_are_done(
    gateway: FakeGateway,
    wizard: Wizard,
    setup: Setup,  # noqa: F811
) -> None:
    helper, entry_id = wizard
    jobs, _ = setup
    await helper.async_take(entry_id, SECOND)
    read_id = await helper.async_read(entry_id, SECOND, FIRST)
    await _result(jobs)
    await helper.async_check(entry_id, SECOND, read_id=read_id, settings=["timer"])
    await _result(jobs)
    assert await _done(wizard) == ["settings"]
    assert _writes(gateway) == []


async def test_settings_need_a_device_that_was_read_in(
    gateway: FakeGateway, wizard: Wizard
) -> None:
    helper, entry_id = wizard
    with pytest.raises(JobError, match="not being set up"):
        await helper.async_settings(entry_id, FIRST)
    await _taken(gateway, wizard)
    device = gateway.devices[-1]
    del device["configuration"], device["linkTables"]
    (shown,) = (await helper.async_state(entry_id))["setups"]
    assert shown["actuator"] and not shown["readable"]
    with pytest.raises(JobError, match="not read the settings"):
        await helper.async_settings(entry_id, NEW)
    gateway.devices.remove(device)
    with pytest.raises(JobError, match="did not return the requested"):
        await helper.async_settings(entry_id, NEW)
    assert (await helper.async_state(entry_id))["setups"][0]["missing"]


# -- reception -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("dbm", "answered", "asked", "rating"),
    [
        (-60, 3, 3, "good"),
        (-78, 3, 3, "fair"),
        (-82, 3, 3, "weak"),
        (-60, 2, 3, "weak"),
        (None, 0, 3, "none"),
        (None, 3, 3, "unknown"),
        (-90, 1, 0, "weak"),
    ],
)
def test_reception_in_one_word(
    dbm: int | None, answered: int, asked: int, rating: str
) -> None:
    assert rate(dbm, answered, asked) == rating


@pytest.mark.parametrize(
    ("answers", "rating", "dbm"),
    [
        ([-60, -61, -64], "good", -61),
        ([-88, -90, -86], "weak", -88),
        ([-60, None, -60], "weak", -60),
        ([None, None, None], "none", None),
    ],
)
async def test_reception_is_measured_with_status_queries(
    hass: HomeAssistant,
    gateway: FakeGateway,
    wizard: Wizard,
    answers: list[int | None],
    rating: str,
    dbm: int | None,
) -> None:
    """Three questions that switch nothing; an old value does not count."""
    helper, entry_id = wizard
    await _taken(gateway, wizard)
    await hass.async_block_till_done()
    left = list(answers)

    async def answer(method: str, path: str, body: Any) -> None:
        if method == "PUT" and path == f"/devices/{NEW}/state":
            if (strength := left.pop(0)) is not None:
                hass.async_create_task(
                    gateway.push(
                        telegram(
                            NEW,
                            [{"key": "switch", "channel": "0", "value": "off"}],
                            telegramInfo={"dbm": strength},
                        )
                    )
                )

    gateway.on_request = answer
    reception = await helper.async_measure(entry_id, NEW)
    assert (reception["rating"], reception["dbm"]) == (rating, dbm)
    assert reception["answered"] == sum(a is not None for a in answers)
    sent = _writes(gateway)
    assert len(sent) == 3
    for _, path, body in sent:
        assert path == f"/devices/{NEW}/state"
        assert {f["key"] for f in body["state"]["functions"]} <= {"query", "channel"}
    # Without an answer the step stays open.
    assert await _done(wizard) == ["name", *(["reception"] if rating != "none" else [])]


async def test_a_silent_gateway_says_nothing_about_the_device(
    hass: HomeAssistant, gateway: FakeGateway, wizard: Wizard
) -> None:
    helper, entry_id = wizard
    await _taken(gateway, wizard)
    coordinator = helper._manager._coordinator(entry_id)
    with (
        patch.object(type(coordinator), "available", False),
        pytest.raises(JobError, match="does not answer"),
    ):
        await helper.async_measure(entry_id, NEW)
    assert await _done(wizard) == ["name"]


async def test_a_sensor_is_not_asked(gateway: FakeGateway, wizard: Wizard) -> None:
    helper, entry_id = wizard
    gateway.devices[-1]["dbm"] = -85
    await helper.async_take(entry_id, "0511D001")
    reception = await helper.async_measure(entry_id, "0511D001")
    assert reception["rating"] == "weak" and reception["asked"] == 0
    assert _writes(gateway) == []


# -- backup and the end --------------------------------------------------------


async def test_the_backup_step_and_the_end(
    hass: HomeAssistant,
    gateway: FakeGateway,
    wizard: Wizard,
    setup: Setup,  # noqa: F811
) -> None:
    """The step is done with a backup that holds everything."""
    helper, entry_id = wizard
    jobs, _ = setup
    await _taken(gateway, wizard)
    await helper.async_backup(entry_id, NEW, radio=False)
    assert (await _result(jobs))["outcome"] == "incomplete"
    assert await _done(wizard) == ["name"]
    gateway.responses["/devices/states"] = {
        "header": {"httpStatus": 200},
        "states": [],
    }
    await helper.async_backup(entry_id, NEW, radio=False)
    assert (await _result(jobs))["outcome"] != "incomplete"
    assert await _done(wizard) == ["name", "backup"]
    assert await helper.async_count() == 1

    # Another start of Home Assistant knows what is still to do.
    again = DeviceSetup(hass, jobs)
    assert await _done((again, entry_id)) == ["name", "backup"]
    await again.async_finish(entry_id, NEW)
    assert (await again.async_state(entry_id))["setups"] == []
    assert await again.async_count() == 0
    with pytest.raises(JobError, match="not being set up"):
        await again.async_backup(entry_id, NEW, radio=False)


async def test_a_failed_backup_leaves_the_step_open(
    gateway: FakeGateway,
    wizard: Wizard,
    setup: Setup,  # noqa: F811
) -> None:
    helper, entry_id = wizard
    jobs, _ = setup
    await _taken(gateway, wizard)
    gateway.status["/devices"] = 500
    await helper.async_backup(entry_id, NEW, radio=False)
    await _error(jobs)
    del gateway.status["/devices"]
    assert await _done(wizard) == ["name"]


async def test_an_unreadable_list_does_not_stop_the_page(
    hass: HomeAssistant, wizard: Wizard
) -> None:
    helper, entry_id = wizard
    with patch.object(Store, "async_load", side_effect=HomeAssistantError("broken")):
        assert (await helper.async_state(entry_id))["setups"] == []


async def test_the_commands_are_for_administrators(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    manager: BackupManager,  # noqa: F811
    login: Login,  # noqa: F811
    setup: Setup,  # noqa: F811
) -> None:
    entry: ConfigEntry = setup[1]
    device = {"entry_id": entry.entry_id, "device": FIRST}
    names = ("state", "learn", "take", "settings", "read", "check", "write")
    names += ("measure", "backup", "finish")
    guest = await hass.auth.async_create_user("Guest", group_ids=["system-users"])
    async with (await login(guest)).connect() as call:
        extra: dict[str, dict[str, Any]] = {
            "learn": {"active": True},
            "read": {"source": SOURCE},
            "write": {"check_id": "x"},
        }
        for name in names:
            fields = {"entry_id": "x"} if name in ("state", "learn") else device
            answer = await call(f"setup_{name}", **fields, **extra.get(name, {}))
            assert answer["error"]["code"] == "unauthorized", name

    async with (await login(admin)).connect() as call:

        async def ask(name: str, **fields: Any) -> Any:
            answer = await call(name, **fields)
            assert answer["success"], answer
            return answer["result"]

        assert (await ask("info"))["setups"] == 0
        await ask("setup_take", **device)
        assert (await ask("info"))["setups"] == 1
        state = await ask("setup_state", entry_id=entry.entry_id)
        assert [d["id"] for d in state["setups"]] == [FIRST]
        assert OTHER in {d["id"] for d in state["others"]}
        await ask("setup_learn", entry_id=entry.entry_id, active=True)
        await ask("setup_learn", entry_id=entry.entry_id, active=False)
        assert (await ask("setup_settings", **device))[0]["key"]
        assert (await ask("setup_measure", **device))["rating"] == "none"
        read_id = await ask("setup_read", **device, source=SOURCE)
        await _result(manager)
        check_id = await ask(
            "setup_check", **device, read_id=read_id, settings=["timer"]
        )
        await _result(manager)
        await ask("setup_write", **device, check_id=check_id)
        await _result(manager)
        await ask("setup_backup", **device)
        await _result(manager)
        await ask("setup_finish", **device)
        assert (await ask("info"))["setups"] == 0
        both = await call("setup_check", **device, read_id="x", template_id="y")
        assert both["error"]["code"] == "invalid_format"


async def test_any_actuator_can_be_changed_by_hand(
    hass: HomeAssistant,
    gateway: FakeGateway,
    admin: User,  # noqa: F811
    manager: BackupManager,  # noqa: F811
    login: Login,  # noqa: F811
    setup: Setup,  # noqa: F811
) -> None:
    """The plan offers it for devices that were never set up here."""
    entry: ConfigEntry = setup[1]
    device = {"entry_id": entry.entry_id, "device": FIRST}
    guest = await hass.auth.async_create_user("Guest", group_ids=["system-users"])
    async with (await login(guest)).connect() as call:
        for name, extra in (("settings", {}), ("check", {"parameters": {}})):
            answer = await call(f"device_{name}", **device, **extra)
            assert answer["error"]["code"] == "unauthorized", name

    async with (await login(admin)).connect() as call:
        early = await call("device_check", **device, parameters={"timer": 90})
        assert not early["success"]
        read = await call("device_settings", **device)
        timer = next(item for item in read["result"] if item["key"] == "timer")
        assert timer["range"]
        assert (await call("info"))["result"]["setups"] == 0

        unknown = await call("device_check", **device, parameters={"secret": 1})
        assert not unknown["success"]
        gateway.requests.clear()
        check = await call(
            "device_check", **device, parameters={"timer": timer["raw"] + 60}
        )
        result = await _result(manager)
        assert len(result["devices"][0]["changes"]) == 1
        assert not _writes(gateway)
        written = await call("gateway_restore", check_id=check["result"])
        assert written["success"], written
        done = await _result(manager)
        assert not done["devices"][0]["errors"]
        assert done["undo_id"]
        assert _writes(gateway)


async def test_a_blind_being_measured_is_left_alone(
    wizard: Wizard,
    setup: Setup,  # noqa: F811
) -> None:
    helper, entry_id = wizard
    with (
        patch.object(setup[0], "_raised_blinds", return_value={BLIND: "Blind"}),
        pytest.raises(JobError),
    ):
        await helper.async_device_settings(entry_id, BLIND)
