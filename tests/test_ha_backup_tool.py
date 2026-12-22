"""Tests for the pure helpers of tools/ha_backup/ha_integration_backup.py."""

from __future__ import annotations

import argparse

from tools.ha_backup.ha_integration_backup import (
    GATEWAY_PLACEHOLDER,
    KEEP,
    Comparison,
    GatewayMatch,
    Maps,
    Restorer,
    Snapshot,
    backup_blueprint,
    backup_dashboards,
    config_path,
    custom_title,
    device_keys,
    entity_key,
    find_gateway_prefix,
    flag_change,
    flow_payload,
    flow_values,
    portable,
    read_gateway_address,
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


class _FakeClient:
    """Answers blueprint/import like Home Assistant."""

    def __init__(self, raw: str | None) -> None:
        self.raw = raw
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def ws(self, msg_type: str, **payload: object) -> object:
        self.calls.append((msg_type, payload))
        return {"raw_data": self.raw}


async def test_blueprint_read_from_config_dir(tmp_path) -> None:
    """A blueprint file below the config folder is copied exactly."""
    folder = tmp_path / "blueprints" / "automation" / "marc"
    folder.mkdir(parents=True)
    (folder / "aus.yaml").write_text("blueprint:\n  name: Aus\n", encoding="utf-8")
    client = _FakeClient("unused")
    record = await backup_blueprint(
        client, "automation", "marc/aus.yaml", {"metadata": {}}, str(tmp_path)
    )
    assert record["content"] == "blueprint:\n  name: Aus\n"
    assert record["origin"] == "config_dir"
    assert client.calls == []


async def test_blueprint_path_cannot_leave_the_blueprint_folder(tmp_path) -> None:
    """A path that climbs out of blueprints/ is never read."""
    (tmp_path / "secrets.yaml").write_text("password: x\n", encoding="utf-8")
    (tmp_path / "blueprints" / "automation").mkdir(parents=True)
    record = await backup_blueprint(
        _FakeClient(None),
        "automation",
        "../../secrets.yaml",
        {"metadata": {}},
        str(tmp_path),
    )
    assert record["content"] is None


async def test_blueprint_falls_back_to_source_url() -> None:
    """Without a config folder the source URL is imported through HA."""
    client = _FakeClient("blueprint: {}")
    url = "https://example.invalid/bp.yaml"
    record = await backup_blueprint(
        client, "automation", "x/bp.yaml", {"metadata": {"source_url": url}}, None
    )
    assert record["content"] == "blueprint: {}"
    assert record["origin"] == "source_url"
    assert client.calls == [("blueprint/import", {"url": url})]


def test_flag_change_follows_the_backup() -> None:
    """On stays on, the user's off stays off, other reasons are left alone."""
    assert flag_change(None, "user") is None
    assert flag_change(None, "integration") is None
    assert flag_change("user", None) == "user"
    assert flag_change("integration", None) is KEEP
    assert flag_change("user", "user") is KEEP
    assert flag_change(None, "config_entry") is KEEP


def test_generated_gateway_title_is_not_carried_over() -> None:
    """A title made from the gateway ID belongs to that gateway only."""
    assert custom_title({"title": "OPUS EAG123", "prefix": "EAG123"}) is None
    assert custom_title({"title": "Keller", "prefix": "EAG123"}) == "Keller"
    assert custom_title({"title": "Opus GreenNet (5569)", "prefix": "05215569"}) is None


class _RestClient:
    """Answers the reconfigure flow like Home Assistant."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    async def rest(
        self, method: str, path: str, data: object = None
    ) -> tuple[int, object]:
        self.calls.append((method, path))
        if method == "DELETE":
            return 200, {}
        return 200, {
            "type": "form",
            "flow_id": "f1",
            "data_schema": [
                {"name": "host", "default": "192.0.2.10"},
                {"name": "port", "default": 443},
                {"name": "username", "default": "admin"},
                {"name": "password", "description": {"suggested_value": "geheim"}},
            ],
        }


async def test_gateway_address_never_keeps_the_password() -> None:
    """Only host and port leave the reconfigure form, and the flow is closed."""
    client = _RestClient()
    result = await read_gateway_address(client, "opus_greennet", "entry1")
    assert result == {"host": "192.0.2.10", "port": 443}
    assert ("DELETE", "/api/config/config_entries/flow/f1") in client.calls


class _LovelaceClient:
    """Answers the lovelace commands like Home Assistant."""

    configs = {
        None: {"views": [{"cards": [{"type": "tile", "entity": "light.a"}]}]},
        "opus": {"views": [{"cards": [{"entity": "sensor.b"}]}]},
        "other": {"views": [{"cards": [{"entity": "sun.sun"}]}]},
    }

    async def ws(self, msg_type: str, **payload: object) -> object:
        if msg_type == "lovelace/dashboards/list":
            return [
                {"url_path": "opus", "title": "OPUS", "mode": "storage"},
                {"url_path": "other", "title": "Andere", "mode": "storage"},
            ]
        return self.configs[payload["url_path"]]


async def test_only_dashboards_with_kept_entities_are_saved() -> None:
    """Dashboards without any of the entities stay out of the backup."""
    saved = await backup_dashboards(
        _LovelaceClient(), {"light.a", "sensor.b"}, False, []
    )
    assert [d["url_path"] for d in saved] == [None, "opus"]
    everything = await backup_dashboards(_LovelaceClient(), set(), True, [])
    assert len(everything) == 3


def _backup(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "areas": [{"area_id": "kueche", "name": "Küche"}],
        "labels": [],
        "floors": [],
        "gateways": [{"title": "OPUS EAG1", "prefix": "EAG1", "host": "192.0.2.1"}],
        "devices": [
            {
                "id": OLD_DEVICE,
                "keys": ["@GW@_D1"],
                "name": "Licht",
                "area_id": "kueche",
            }
        ],
        "entities": [
            {
                "entity_id": "light.licht",
                "id": "e1",
                "key": "light|@GW@_D1_0",
                "icon": None,
                "area_id": None,
                "hidden_by": None,
            }
        ],
        "configs": [
            {
                "kind": "automation",
                "key": "1",
                "entity_id": "automation.a",
                "config": {"triggers": [{"device_id": OLD_DEVICE}]},
            }
        ],
        "dashboards": [],
    }
    base.update(overrides)
    return base


def test_compare_ignores_new_registry_ids_after_a_gateway_change() -> None:
    """Same setup on a new gateway: only the swap itself is reported."""
    old = _backup()
    new = _backup(
        gateways=[{"title": "OPUS EAG2", "prefix": "EAG2", "host": "192.0.2.1"}],
        devices=[
            {
                "id": NEW_DEVICE,
                "keys": ["@GW@_D1"],
                "name": "Licht",
                "area_id": "kueche",
            }
        ],
        configs=[
            {
                "kind": "automation",
                "key": "1",
                "entity_id": "automation.a",
                "config": {"triggers": [{"device_id": NEW_DEVICE}]},
            }
        ],
    )
    result = Comparison(old, new).run()
    assert list(result.sections) == ["Gateways"]
    assert "EAG1 -> EAG2" in result.sections["Gateways"][0]


def test_compare_lists_changed_missing_and_new_items() -> None:
    """Changed fields, removed and added items show up by section."""
    old = _backup()
    entity = {
        **old["entities"][0],  # type: ignore[index]
        "icon": "mdi:lamp",
        "hidden_by": "user",
    }
    new = _backup(
        entities=[entity, {"entity_id": "sensor.neu", "id": "e2"}],
        configs=[],
        dashboards=[{"url_path": "x", "title": "X", "config": {}}],
    )
    result = Comparison(old, new).run()
    changed = result.sections["Entitäten"]
    assert any("icon None -> 'mdi:lamp'" in line for line in changed)
    assert any("hidden_by None -> 'user'" in line for line in changed)
    assert "+ sensor.neu" in changed
    assert result.sections["Automationen, Skripte, Szenen"] == ["- automation.a"]
    assert result.sections["Dashboards"] == ["+ X"]


async def test_unreadable_blueprint_file_falls_back_to_source_url(tmp_path) -> None:
    """A blueprint file that is not UTF-8 does not stop the backup."""
    folder = tmp_path / "blueprints" / "automation"
    folder.mkdir(parents=True)
    (folder / "bad.yaml").write_bytes(b"name: \xe4\xff\n")
    client = _FakeClient("blueprint: {}")
    url = "https://example.invalid/bad.yaml"
    record = await backup_blueprint(
        client,
        "automation",
        "bad.yaml",
        {"metadata": {"source_url": url}},
        str(tmp_path),
    )
    assert record["content"] == "blueprint: {}"
    assert record["origin"] == "source_url"


def test_gateways_are_paired_by_id_then_by_what_is_left() -> None:
    """One swapped gateway is found; two swapped ones cannot be told apart."""
    saved = {
        "gateways": [
            {"entry_id": "a", "prefix": "EAG1"},
            {"entry_id": "b", "prefix": "EAG2"},
        ]
    }
    one_new = GatewayMatch(
        saved,
        [{"entry_id": "x", "prefix": "EAG9"}, {"entry_id": "y", "prefix": "EAG1"}],
    )
    assert one_new.pairs == {"a": "y", "b": "x"}
    both_new = GatewayMatch(
        saved,
        [{"entry_id": "x", "prefix": "EAG8"}, {"entry_id": "y", "prefix": "EAG9"}],
    )
    assert both_new.candidates("a", ["@GW@_D1"]) == ["x", "y"]
    assert both_new.candidates("a", ["sensor|@GW@_gateway_uptime"]) == []
    one_gone = GatewayMatch(saved, [{"entry_id": "y", "prefix": "EAG1"}])
    assert one_gone.absent("b") and not one_gone.absent("a")
    assert one_gone.candidates("b", ["@GW@_D1"]) == []


def test_a_key_from_a_file_stays_one_part_of_the_path() -> None:
    """A made-up automation ID cannot reach another part of the API."""
    assert config_path("automation", "1700") == "/api/config/automation/config/1700"
    assert config_path("automation", "../../x?y") == (
        "/api/config/automation/config/..%2F..%2Fx%3Fy"
    )


async def test_leftover_of_a_deleted_helper_does_not_count_as_the_helper() -> None:
    """After a power cut the entity can outlive its config entry."""
    helper = {"domain": "switch_as_x", "entity_ids": ["light.a"], "title": "A"}
    entity = {
        "entity_id": "light.a",
        "platform": "switch_as_x",
        "config_entry_id": "weg",
    }
    args = argparse.Namespace(apply=False, overwrite=False)
    restorer = Restorer(
        None,  # type: ignore[arg-type]
        {"integration": "opus_greennet", "entities": []},
        args,
    )
    restorer.snap = Snapshot(
        entities=[entity],
        devices=[],
        areas=[],
        floors=[],
        labels=[],
        categories={},
        states={"light.a": {}},
        entries=[{"entry_id": "weg"}],
    )
    assert restorer.helper_exists(helper) is entity
    restorer.snap.entries = []
    assert restorer.helper_exists(helper) is None
    await restorer.remove_leftovers(helper)
    assert not restorer.taken("light.a")
    assert restorer.report.counts == {"Reste gelöschter Helfer entfernt": 1}
