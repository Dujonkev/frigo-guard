"""Tests dans Home Assistant."""

from datetime import timedelta
from pathlib import Path
from unittest.mock import PropertyMock, patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.frigo_guard.const import DOMAIN
from custom_components.frigo_guard.diagnostics import async_get_config_entry_diagnostics

SOURCE = "sensor.thermo_frigo_temperature"
DOOR = "binary_sensor.porte_frigo"
STATUS = "sensor.frigo_status"
THRESHOLDS = {
    "warn_temperature": 5,
    "danger_temperature": 8,
    "delay_minutes": 20,
    "critical_hours": 2,
    "silent_hours": 3,
    "door_minutes": 3,
}
OPTIONS = {"kind": "fridge", "temperature_sensor": SOURCE, "door_sensor": DOOR, **THRESHOLDS}


def set_temp(hass: HomeAssistant, value: str, unit: str = "°C") -> None:
    hass.states.async_set(
        SOURCE, value, {"unit_of_measurement": unit, "device_class": "temperature"}
    )


async def setup(hass: HomeAssistant, **options: object) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title="Frigo", options={**OPTIONS, **options})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def forward(hass: HomeAssistant, freezer: FrozenDateTimeFactory, **delta: float) -> None:
    freezer.tick(timedelta(**delta))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_flow(hass: HomeAssistant) -> None:
    set_temp(hass, "4")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    source = {"name": "Congélo", "kind": "freezer", "temperature_sensor": SOURCE}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], source)
    assert result["step_id"] == "thresholds"
    suggested = {str(k): k.description["suggested_value"] for k in result["data_schema"].schema}
    assert suggested["warn_temperature"] == -15
    bad = {**THRESHOLDS, "danger_temperature": 5}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], bad)
    assert result["errors"] == {"danger_temperature": "danger_below_warn"}
    bad = {**THRESHOLDS, "delay_minutes": 200}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], bad)
    assert result["errors"] == {"critical_hours": "critical_below_delay"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], THRESHOLDS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Congélo"
    await hass.async_block_till_done()

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], source)
    assert result["reason"] == "already_configured"


async def test_alert_cycle(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    set_temp(hass, "4.2")
    entry = await setup(hass)
    assert hass.states.get(STATUS).state == "ok"
    assert hass.states.get("binary_sensor.frigo_too_warm").state == "off"
    set_temp(hass, "8.4")
    await forward(hass, freezer, minutes=21)
    assert hass.states.get(STATUS).state == "warm"
    assert hass.states.get("binary_sensor.frigo_too_warm").state == "on"
    assert hass.states.get("sensor.frigo_time_above_threshold").state == "21"
    assert hass.states.get("sensor.frigo_highest_temperature_reached").state == "8.4"
    await forward(hass, freezer, minutes=100)
    assert hass.states.get(STATUS).state == "critical"
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["status"] == "critical"
    set_temp(hass, "4")
    await hass.async_block_till_done()
    assert hass.states.get(STATUS).state == "ok"


async def test_frozen_sensor(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    set_temp(hass, "4")
    await setup(hass)
    await forward(hass, freezer, hours=2)
    set_temp(hass, "4")  # même valeur, mais le capteur a bien parlé
    await forward(hass, freezer, hours=2)
    assert hass.states.get(STATUS).state == "ok"
    await forward(hass, freezer, hours=1, minutes=1)
    assert hass.states.get(STATUS).state == "no_data"
    assert hass.states.get("binary_sensor.frigo_sensor_silent").state == "on"
    assert hass.states.get("binary_sensor.frigo_too_warm").state == "unknown"


@pytest.mark.parametrize("value", ["unknown", "unavailable", "abc", "nan"])
async def test_bad_values(hass: HomeAssistant, value: str) -> None:
    set_temp(hass, value)
    await setup(hass)
    assert hass.states.get(STATUS).state == "no_data"


async def test_fahrenheit(hass: HomeAssistant) -> None:
    set_temp(hass, "39.2", "°F")
    await setup(hass, delay_minutes=0)
    assert hass.states.get(STATUS).state == "ok"
    assert hass.states.get(STATUS).attributes["temperature"] == pytest.approx(4)


async def test_door(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    set_temp(hass, "4")
    hass.states.async_set(DOOR, "off")
    await setup(hass)
    hass.states.async_set(DOOR, "on")
    await forward(hass, freezer, minutes=2)
    assert hass.states.get("binary_sensor.frigo_door_left_open").state == "off"
    await forward(hass, freezer, minutes=2)
    assert hass.states.get("binary_sensor.frigo_door_left_open").state == "on"


async def test_episode_survives_reload(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    set_temp(hass, "9")
    entry = await setup(hass)
    await forward(hass, freezer, minutes=30)
    options = {k: v for k, v in OPTIONS.items() if k not in ("kind", "door_sensor")}
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], options)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.options["kind"] == "fridge" and "door_sensor" not in entry.options
    # Le capteur reparle après le redémarrage : l'épisode n'est pas remis à zéro.
    set_temp(hass, "9.1")
    await forward(hass, freezer, minutes=95)
    assert hass.states.get(STATUS).state == "critical"
    assert await hass.config_entries.async_remove(entry.entry_id)


async def test_blueprint(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Le blueprint livré prévient bien quand le frigo chauffe."""
    calls = async_mock_service(hass, "notify", "test")
    set_temp(hass, "9")
    await setup(hass)
    folder = Path(__file__).parent.parent / "blueprints/automation"
    with patch(
        "homeassistant.components.blueprint.models.DomainBlueprints.blueprint_folder",
        new_callable=PropertyMock,
        return_value=folder,
    ):
        action = {
            "action": "notify.test",
            "data": {"title": "{{ titre }}", "message": "{{ message }}"},
        }
        assert await async_setup_component(
            hass,
            "automation",
            {
                "automation": {
                    "use_blueprint": {
                        "path": "frigo_guard/alerte_frigo.yaml",
                        "input": {"etat": STATUS, "actions": [action]},
                    }
                }
            },
        )
        await hass.async_block_till_done()
    await forward(hass, freezer, minutes=21)
    assert len(calls) == 1
    assert calls[0].data["title"] == "⚠️ Frigo trop chaud"
    assert calls[0].data["message"].startswith("9.0 °C")
    await forward(hass, freezer, minutes=1)
    set_temp(hass, "4")
    await forward(hass, freezer, minutes=1)
    assert calls[1].data["title"] == "✅ Frigo de nouveau au froid"
