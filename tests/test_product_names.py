"""Product names of the gateway's catalog in the device information."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from custom_components.opus_greennet.const import DOMAIN
from custom_components.opus_greennet.protocol import product_names
from tests.fake_gateway import EURID, FakeGateway, device_object
from tests.ha_helpers import setup_bridge

DEVICE = "0581AA01"
PRODUCT = "004000000005"
ENGLISH = "(Electronic switches and dimmers with Local Control)"
SWITCH = {
    "productId": PRODUCT,
    "title": "ViACT-1C",
    "description": f"1-Kanal Schaltaktor {ENGLISH}",
}


@pytest.mark.parametrize(
    ("title", "description", "name"),
    [
        ("ViACT-1C", SWITCH["description"], "ViACT-1C, 1-Kanal Schaltaktor"),
        ("BTronic", " Tubular Motor (Blinds)", "BTronic, Tubular Motor"),
        # The description starts with the title.
        ("Fenstergriff", "Fenstergriff - weiß", "Fenstergriff - weiß"),
        # A sentence is no name.
        ("Sensor", "Module for the measurement of " + "values " * 9, "Sensor"),
        ("ViACT", None, "ViACT"),
        ("Line\nbreak\u202e", "", "Line break"),
        ("x" * 200, "", "x" * 60),
        (None, None, None),
        ({"a": 1}, [], None),
    ],
)
def test_name_of_a_product(
    title: object, description: object, name: str | None
) -> None:
    product = {"productId": "00ab", "title": title, "description": description}
    expected = {} if name is None else {"00AB": name}
    assert product_names({"parameters": [product]}) == expected


def test_the_documented_key_wins() -> None:
    old = {**SWITCH, "title": "Old"}
    assert product_names({"parameters": [old], "productIds": [SWITCH]}) == {
        PRODUCT: "ViACT-1C, 1-Kanal Schaltaktor"
    }


@pytest.mark.parametrize("document", [{}, {"parameters": "x"}, {"productIds": [1, {}]}])
def test_an_unusable_catalog(document: dict) -> None:
    assert product_names(document) == {}


@pytest.mark.parametrize(
    ("status", "product", "model"),
    [
        (200, PRODUCT, "ViACT-1C, 1-Kanal Schaltaktor (D2-01-01)"),
        (200, "004000000099", "D2-01-01"),
        (200, "", "D2-01-01"),
        # Without the catalog everything works as before.
        (500, PRODUCT, "D2-01-01"),
        (401, PRODUCT, "D2-01-01"),
        (403, PRODUCT, "D2-01-01"),
    ],
)
async def test_model_of_a_device(
    hass: HomeAssistant, gateway: FakeGateway, status: int, product: str, model: str
) -> None:
    gateway.devices = [device_object(DEVICE, "D2-01-01", productId=product)]
    gateway.responses["/productIds"] = {
        "header": {"httpStatus": 200},
        "parameters": [SWITCH],
    }
    if status != 200:
        gateway.status["/productIds"] = status
    entry = await setup_bridge(hass, gateway)
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"{EURID}_{DEVICE}"), entry.entry_id
    )
    assert device is not None
    assert device.model == model
    assert device.model_id == (product or None)
    assert len(gateway.requests_to("GET", "/productIds")) == 1


async def test_the_names_are_read_again_after_a_failure(
    hass: HomeAssistant, gateway: FakeGateway
) -> None:
    gateway.devices = [device_object(DEVICE, "D2-01-01", productId=PRODUCT)]
    gateway.responses["/productIds"] = {
        "header": {"httpStatus": 200},
        "parameters": [SWITCH],
    }
    gateway.status["/productIds"] = 503
    entry = await setup_bridge(hass, gateway)
    coordinator = entry.runtime_data.coordinator

    def model() -> str | None:
        device = dr.async_get(hass).async_get_device_by_identifier(
            (DOMAIN, f"{EURID}_{DEVICE}"), entry.entry_id
        )
        assert device is not None
        return device.model

    await coordinator._async_periodic_refresh()  # noqa: SLF001
    assert model() == "D2-01-01"
    del gateway.status["/productIds"]
    await coordinator._async_periodic_refresh()  # noqa: SLF001
    assert model() == "ViACT-1C, 1-Kanal Schaltaktor (D2-01-01)"
    # Once is enough.
    asked = len(gateway.requests_to("GET", "/productIds"))
    await coordinator._async_periodic_refresh()  # noqa: SLF001
    assert len(gateway.requests_to("GET", "/productIds")) == asked
