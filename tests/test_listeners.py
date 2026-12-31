"""Listeners end with the last gateway and begin again with a new one."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.core import CALLBACK_TYPE, HomeAssistant

from custom_components.opus_greennet.listeners import async_listen_while_set_up
from tests.fake_gateway import FakeGateway
from tests.ha_helpers import setup_bridge


async def test_listening_from_the_first_to_the_last_gateway(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    running: list[str] = []

    def listen(name: str) -> CALLBACK_TYPE:
        running.append(name)
        return lambda: running.remove(name)

    async_listen_while_set_up(hass, lambda: listen("one"))
    assert running == []
    entry = await setup_bridge(hass, gateway)
    assert running == ["one"]
    async_listen_while_set_up(hass, lambda: listen("two"))
    assert running == ["one", "two"]

    # Devices can be renamed while the gateway is switched off here.
    await hass.config_entries.async_set_disabled_by(
        entry.entry_id, ConfigEntryDisabler.USER
    )
    assert running == ["one", "two"]
    await hass.config_entries.async_remove(entry.entry_id)
    assert running == []
    await setup_bridge(hass, gateway)
    assert running == ["one", "two"]
