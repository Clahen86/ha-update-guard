"""Other homes' experience, putting a rename right, going back for Home Assistant itself."""

import time

from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, issue_registry as ir

from custom_components.update_guard import fixer, notes
from custom_components.update_guard.community import Community, key_of
from custom_components.update_guard.const import DOMAIN

from .test_init import _mock_github, _setup


def test_renames_only_plain_dotted_renames():
    assert notes.renames("The `mqtt.publish_json` action has been renamed to `mqtt.publish`.") == [["mqtt.publish_json", "mqtt.publish"]]
    assert notes.renames("`light.old_thing` → `light.new_thing`") == [["light.old_thing", "light.new_thing"]]
    assert notes.renames("Use `light.toggle` instead of `light.flip`") == []  # not a plain rename: never a guess
    assert notes.renames("`climate.set_aux_heat` was removed, use `switch.turn_on`") == []
    assert notes.renames("Option `serial` → `adapter`") == []  # a plain option name: may mean something else here
    f = notes.parse_breaking_changes(
        "## Backward-incompatible changes\n{% details \"MQTT\" %}\nThe `mqtt.publish_json` action has been renamed "
        "to `mqtt.publish`. See [/integrations/mqtt].\n{% enddetails %}\n\n## All changes")
    assert f and f[0].fix == [["mqtt.publish_json", "mqtt.publish"]]


async def test_fix_changes_exact_values_keeps_a_copy(hass: HomeAssistant, tmp_path) -> None:
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "automations.yaml").write_text(
        "- id: '1'\n  alias: Dørklokke\n  triggers: []\n  actions:\n  - action: mqtt.publish_json\n    data:\n      topic: x\n"
        "      payload: 'mqtt.publish_json is old'\n- id: '2'\n  alias: Andet\n  actions:\n  - action: light.turn_on\n")
    (tmp_path / "scripts.yaml").write_text("ring:\n  alias: Ring\n  sequence:\n  - service: mqtt.publish_json\n")
    reload_a = async_mock_service(hass, "automation", "reload")
    reload_s = async_mock_service(hass, "script", "reload")
    pre = await fixer.async_preview(hass, "mqtt.publish_json", "mqtt.publish")
    assert [p["name"] for p in pre] == ["Dørklokke", "Ring"]
    done = await fixer.async_apply(hass, "mqtt.publish_json", "mqtt.publish")
    assert len(done) == 2 and len(reload_a) == 1 and len(reload_s) == 1
    text = (tmp_path / "automations.yaml").read_text()
    assert "action: mqtt.publish\n" in text and "mqtt.publish_json is old" in text  # only the exact value
    assert "light.turn_on" in text and "id: '1'" in text
    assert "service: mqtt.publish\n" in (tmp_path / "scripts.yaml").read_text()
    assert len(list(tmp_path.glob("automations.yaml.bak-update-guard-*"))) == 1
    assert await fixer.async_apply(hass, "serial", "adapter") == []  # never a plain name


async def test_community_numbers_mark_an_update(hass: HomeAssistant) -> None:
    c = Community(hass, coordinator=type("C", (), {"_text": lambda self, k: "{bad} of {n}", "_hacs_domain": lambda *a: None})())
    c.counts = {"core@2026.12.3": {"n": 40, "bad": 9}, "core@2026.12.2": {"n": 2, "bad": 1}}
    bad = {"kind": "core", "entity_id": None, "latest": "2026.12.3", "level": "safe", "findings": []}
    few = {"kind": "core", "entity_id": None, "latest": "2026.12.2", "level": "safe", "findings": []}
    await c.mark([bad, few])
    assert bad["community"] == {"n": 40, "bad": 9} and bad["level"] == "check" and bad["findings"][0]["text"] == "9 of 40"
    assert "community" not in few and few["level"] == "safe"  # too few to show


async def test_keys_never_hold_a_device_name(hass: HomeAssistant) -> None:
    e = er.async_get(hass).async_get_or_create("update", "esphome", "abc", suggested_object_id="stue_lampe_firmware")
    hass.states.async_set(e.entity_id, "on", {"title": "ESPHome", "friendly_name": "Stue lampe Firmware"})
    assert key_of(hass, e.entity_id, "other") == "fw:esphome:esphome"
    assert key_of(hass, None, "core") == "core"


async def test_core_can_go_back(hass: HomeAssistant, aioclient_mock, hass_storage) -> None:
    _mock_github(aioclient_mock)
    hass_storage["update_guard.after"] = {"version": 1, "key": "update_guard.after",
                                          "data": {"baseline": {"time": time.time() - 60, "ok": ["sensor.x"], "loaded": []}, "core": "2026.9.0"}}
    hassio = MockConfigEntry(domain="hassio", data={})
    hassio.add_to_hass(hass)
    e = er.async_get(hass).async_get_or_create("update", "hassio", "home_assistant_core_version_latest",
                                               suggested_object_id="home_assistant_core_update", config_entry=hassio)
    hass.states.async_set(e.entity_id, "off", {"installed_version": "2026.10.0", "supported_features": 15})
    entry = await _setup(hass)
    checker = entry.runtime_data.after
    await checker._report(checker.batch, {"entities": ["sensor.x"], "entries": []})
    issues = [i for (d, _), i in ir.async_get(hass).issues.items() if d == DOMAIN and i.issue_id.startswith("after_")]
    assert issues and issues[0].data["rollback"][0]["entity_id"] == e.entity_id
    assert issues[0].data["rollback"][0]["version"] == "2026.9.0"
