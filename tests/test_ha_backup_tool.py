"""Tests for the pure helpers of tools/ha_backup/ha_integration_backup.py."""

from __future__ import annotations

from tools.ha_backup.ha_integration_backup import (
    GATEWAY_PLACEHOLDER,
    Maps,
    device_keys,
    entity_key,
    find_gateway_prefix,
    flow_payload,
    flow_values,
    portable,
    referenced_tokens,
)

OLD_DEVICE = "d94d081ea0ce9c756eaceda145a50ed0"
NEW_DEVICE = "665b351c873c6b17292db378911ff2f4"


def test_gateway_prefix_is_the_bare_gateway_identifier() -> None:
    """The gateway device's identifier prefixes all other devices."""
    idents = ["EAG111", "EAG111_0511A1B2", "EAG111_0511C3D4"]
    assert find_gateway_prefix(idents) == "EAG111"


def test_gateway_prefix_missing_without_gateway_device() -> None:
    """Without a common prefix there is nothing to strip."""
    assert find_gateway_prefix(["a_1", "b_2"]) is None
    assert find_gateway_prefix([]) is None


def test_keys_survive_a_gateway_change() -> None:
    """Old and new gateway produce the same portable keys."""
    old = {"entity_id": "switch.trockner_channel_0", "unique_id": "EAG111_0511A1B2_ch0"}
    new = {
        "entity_id": "switch.trockner_channel_0_2",
        "unique_id": "EAG999_0511A1B2_ch0",
    }
    assert entity_key(old, ["EAG111"]) == entity_key(new, ["EAG999"])
    assert portable("EAG111", ["EAG111"]) == GATEWAY_PLACEHOLDER
    assert portable("EAG1110_x", ["EAG111"]) == "EAG1110_x"
    device = {"identifiers": [["opus_greennet", "EAG111_0511A1B2"], ["other", "x"]]}
    assert device_keys(device, "opus_greennet", ["EAG111"]) == [
        f"{GATEWAY_PLACEHOLDER}_0511A1B2"
    ]


def test_referenced_tokens_finds_entities_and_registry_ids() -> None:
    """Entity IDs in templates and hex IDs in device triggers are found."""
    config = {
        "triggers": [{"trigger": "device", "device_id": OLD_DEVICE}],
        "actions": [
            {"value_template": "{{ is_state('switch.trockner_channel_0','on') }}"}
        ],
    }
    entities, hex_ids = referenced_tokens(config)
    assert "switch.trockner_channel_0" in entities
    assert OLD_DEVICE in hex_ids


def test_rewrite_maps_ids_keys_and_areas() -> None:
    """Rewriting touches mapped IDs only."""
    maps = Maps(
        entity_ids={"light.alt": "light.neu"},
        hex_ids={OLD_DEVICE: NEW_DEVICE},
        areas={"hwr": "hauswirtschaftsraum"},
    )
    config = {
        "device_id": OLD_DEVICE,
        "target": {"entity_id": ["light.alt", "light.alt_2"], "area_id": "hwr"},
        "entities": {"light.alt": {"state": "on"}},
        "message": "hwr bleibt Text",
    }
    assert maps.rewrite(config) == {
        "device_id": NEW_DEVICE,
        "target": {
            "entity_id": ["light.neu", "light.alt_2"],
            "area_id": "hauswirtschaftsraum",
        },
        "entities": {"light.neu": {"state": "on"}},
        "message": "hwr bleibt Text",
    }


def test_flow_values_and_payload_round_trip() -> None:
    """Values read from an options form fill the matching config form."""
    options_form = [
        {
            "name": "entities",
            "required": True,
            "description": {"suggested_value": ["light.a"]},
        },
        {"name": "hide_members", "required": False, "default": False},
        {
            "name": "advanced_options",
            "type": "expandable",
            "schema": [
                {
                    "name": "availability",
                    "description": {"suggested_value": "{{ true }}"},
                }
            ],
        },
    ]
    values = flow_values(options_form)
    assert values == {
        "entities": ["light.a"],
        "hide_members": False,
        "advanced_options": {"availability": "{{ true }}"},
    }
    config_form = [{"name": "name", "required": True}, *options_form]
    payload, missing = flow_payload(config_form, values, "Küche alle")
    assert missing == []
    assert payload["name"] == "Küche alle"
    assert payload["advanced_options"] == {"availability": "{{ true }}"}


def test_flow_payload_reports_missing_required_values() -> None:
    """A required field without saved value is reported, not guessed."""
    payload, missing = flow_payload([{"name": "state", "required": True}], {}, None)
    assert payload == {}
    assert missing == ["state"]
