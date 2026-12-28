"""Tests dans Home Assistant."""

from datetime import timedelta
from pathlib import Path
from unittest.mock import PropertyMock, patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er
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
POWER = "sensor.prise_frigo_puissance"
ENERGY = "sensor.prise_frigo_energie_jour"
STATUS = "sensor.frigo_status"
THRESHOLDS = {
    "warn_temperature": 5,
    "danger_temperature": 8,
    "delay_minutes": 20,
    "critical_hours": 2,
    "silent_hours": 3,
    "door_minutes": 3,
    "pause_minutes": 60,
    "humidity_max": 85,
    "battery_level": 20,
    "daily_energy_min": 0.3,
    "daily_energy_check_hour": 20,
}
# Réglages d'une version 1.0 : les nouvelles options doivent prendre leur valeur par défaut.
OLD = {
    k: v
    for k, v in THRESHOLDS.items()
    if k
    not in (
        "pause_minutes",
        "humidity_max",
        "battery_level",
        "daily_energy_min",
        "daily_energy_check_hour",
    )
}
OPTIONS = {"kind": "fridge", "temperature_sensor": SOURCE, "door_sensor": DOOR, **OLD}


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
    assert hass.states.get("binary_sensor.frigo_door_left_open")
    options = {"temperature_sensor": SOURCE, **THRESHOLDS}
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], options)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.options["kind"] == "fridge" and "door_sensor" not in entry.options
    assert hass.states.get("binary_sensor.frigo_door_left_open") is None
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


def add_sensor(hass: HomeAssistant, name: str, *entities: tuple[str, str | None, str]) -> None:
    """Appareil Zigbee : (entity_id, classe, identifiant unique)."""
    owner = MockConfigEntry(domain="mqtt")
    owner.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=owner.entry_id, identifiers={("mqtt", name)}, name=name
    )
    for entity_id, device_class, unique_id in entities:
        domain, object_id = entity_id.split(".")
        er.async_get(hass).async_get_or_create(
            domain,
            "mqtt",
            unique_id,
            suggested_object_id=object_id,
            device_id=device.id,
            original_device_class=device_class,
        )


async def test_humidity_and_text_battery(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Humidité et pile « low / medium / high » sont trouvées sur le même appareil."""
    add_sensor(
        hass,
        "thermo",
        (SOURCE, "temperature", "1_temperature"),
        ("sensor.thermo_humidite", "humidity", "1_humidity"),
        ("sensor.thermo_pile", None, "1_battery_state_zigbee2mqtt"),
    )
    set_temp(hass, "4")
    hass.states.async_set("sensor.thermo_humidite", "90")
    hass.states.async_set("sensor.thermo_pile", "medium")
    entry = await setup(hass)
    assert hass.states.get("sensor.frigo_humidity").state == "90.0"
    assert hass.states.get("sensor.frigo_sensor_battery").state == "medium"
    assert hass.states.get("binary_sensor.frigo_low_battery").state == "off"
    assert hass.states.get("binary_sensor.frigo_high_humidity").state == "off"
    hass.states.async_set("sensor.thermo_pile", "low")
    await forward(hass, freezer, minutes=61)
    assert hass.states.get("binary_sensor.frigo_low_battery").state == "on"
    assert hass.states.get("binary_sensor.frigo_high_humidity").state == "on"
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["batteries"] == {"temperature": "level"}


async def test_percent_batteries(hass: HomeAssistant) -> None:
    """Le pourcentage passe avant le reste, et la pile de la porte compte aussi."""
    add_sensor(
        hass,
        "thermo",
        (SOURCE, "temperature", "1_t"),
        ("binary_sensor.thermo_pile_faible", "battery", "1_low"),
        ("sensor.thermo_pile", "battery", "1_b"),
    )
    add_sensor(
        hass, "porte", (DOOR, "door", "2_d"), ("binary_sensor.porte_pile", "battery", "2_low")
    )
    set_temp(hass, "4")
    hass.states.async_set("sensor.thermo_pile", "80", {"unit_of_measurement": "%"})
    hass.states.async_set("binary_sensor.porte_pile", "on")
    await setup(hass)
    assert hass.states.get("sensor.frigo_sensor_battery").state == "80.0"
    assert hass.states.get("sensor.frigo_door_sensor_battery").state == "low"
    low = hass.states.get("binary_sensor.frigo_low_battery")
    assert low.state == "on" and low.attributes["temperature"] == 80


async def test_no_extra_sensor(hass: HomeAssistant) -> None:
    set_temp(hass, "4")
    await setup(hass)
    for entity_id in (
        "sensor.frigo_humidity",
        "sensor.frigo_sensor_battery",
        "binary_sensor.frigo_low_battery",
        "sensor.frigo_power",
        "sensor.frigo_daily_energy",
        "binary_sensor.frigo_low_daily_energy",
    ):
        assert hass.states.get(entity_id) is None


async def test_pause_switch(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    set_temp(hass, "9")
    await setup(hass)
    switch = {"entity_id": "switch.frigo_pause"}
    await hass.services.async_call("switch", "turn_on", switch, blocking=True)
    await forward(hass, freezer, minutes=30)
    assert hass.states.get(STATUS).state == "paused"
    assert hass.states.get("binary_sensor.frigo_too_warm").state == "off"
    await forward(hass, freezer, minutes=31)
    assert hass.states.get("switch.frigo_pause").state == "off"
    assert hass.states.get(STATUS).state == "warm"
    await hass.services.async_call("switch", "turn_on", switch, blocking=True)
    assert hass.states.get(STATUS).state == "paused"
    await hass.services.async_call("switch", "turn_off", switch, blocking=True)
    assert hass.states.get(STATUS).state == "warm"


async def test_door_openings(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.move_to("2026-12-24 20:00:00+00:00")
    set_temp(hass, "4")
    hass.states.async_set(DOOR, "off")
    entry = await setup(hass)
    for state in ("on", "off", "on", "unavailable", "on", "off"):
        hass.states.async_set(DOOR, state)
        await hass.async_block_till_done()
    openings = "sensor.frigo_openings_today"
    assert hass.states.get(openings).state == "2"
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(openings).state == "2"
    await forward(hass, freezer, hours=24)
    assert hass.states.get(openings).state == "0"


async def test_incident_and_history_survive_reload(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    set_temp(hass, "9")
    entry = await setup(hass)
    for _ in range(70):
        await forward(hass, freezer, minutes=1)
    set_temp(hass, "4")
    await hass.async_block_till_done()
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    incident = hass.states.get("sensor.frigo_last_warm_up")
    assert incident.attributes["peak"] == 9 and incident.attributes["duration_minutes"] == 70
    assert hass.states.get("sensor.frigo_average_temperature_over_24_h").state == "9.0"
    assert hass.states.get(STATUS).attributes["history"]


async def test_power_and_daily_energy(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Puissance instantanée, énergie journalière (Wh/kWh) et alerte de faible consommation."""
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2026-12-24 10:00:00+00:00")
    set_temp(hass, "4")
    hass.states.async_set(POWER, "0.085", {"unit_of_measurement": "kW", "device_class": "power"})
    hass.states.async_set(ENERGY, "50", {"unit_of_measurement": "Wh", "device_class": "energy"})
    entry = await setup(
        hass,
        power_sensor=POWER,
        daily_energy_sensor=ENERGY,
        daily_energy_min=0.3,
        daily_energy_check_hour=20,
    )
    assert float(hass.states.get("sensor.frigo_power").state) == pytest.approx(85.0)
    assert float(hass.states.get("sensor.frigo_daily_energy").state) == pytest.approx(0.05)
    # Avant l'heure de vérification : pas de fausse alerte.
    assert hass.states.get("binary_sensor.frigo_low_daily_energy").state == "off"

    # À 20 h, la consommation est toujours trop basse : l'alerte se déclenche.
    await forward(hass, freezer, hours=10)
    low = hass.states.get("binary_sensor.frigo_low_daily_energy")
    assert low.state == "on"
    assert low.attributes["threshold"] == 0.3
    assert low.attributes["check_hour"] == 20

    # Le suivi survit au rechargement et au passage de minuit (remise à zéro du capteur).
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.frigo_low_daily_energy").state == "on"

    await forward(hass, freezer, hours=4, minutes=5)
    hass.states.async_set(ENERGY, "0", {"unit_of_measurement": "kWh", "device_class": "energy"})
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.frigo_low_daily_energy").state == "on"
    assert hass.states.get("sensor.frigo_daily_energy").attributes["yesterday"] == pytest.approx(
        0.05
    )

    # Dès que le frigo consomme à nouveau suffisamment, l'alerte s'éteint.
    hass.states.async_set(ENERGY, "0.35", {"unit_of_measurement": "kWh", "device_class": "energy"})
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.frigo_low_daily_energy").state == "off"

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["power_sensor"] == POWER
    assert diagnostics["daily_energy_sensor"] == ENERGY
    assert diagnostics["power"] == pytest.approx(85.0)
    assert diagnostics["daily_energy"] == pytest.approx(0.35)
