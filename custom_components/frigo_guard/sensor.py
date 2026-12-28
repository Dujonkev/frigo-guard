"""Capteurs Frigo Guard."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import FrigoGuardConfigEntry
from .entity import FrigoGuardEntity
from .model import Advice, Status
from .monitor import FrigoMonitor
from .sources import LEVELS, Battery


@dataclass(frozen=True, kw_only=True)
class FrigoSensorDescription(SensorEntityDescription):
    """Capteur et façon de lire sa valeur."""

    value: Callable[[FrigoMonitor], Any]
    exists: Callable[[FrigoMonitor], bool] = lambda monitor: True
    attributes: Callable[[FrigoMonitor], dict[str, Any]] | None = None


def _status_attributes(monitor: FrigoMonitor) -> dict[str, Any]:
    model = monitor.model
    return {
        "temperature": model.temperature,
        "over_since": model.over_since,
        "danger_since": model.danger_since,
        "paused_until": model.paused_until,
        "warn_temperature": model.settings.warn,
        "danger_temperature": model.settings.danger,
        "source": monitor.sensor,
        "history": model.history.curve,
    }


def _incident(monitor: FrigoMonitor, key: str) -> Any:
    incident = monitor.model.last_incident
    return dt_util.parse_datetime(incident[key]) if incident else None


def _incident_attributes(monitor: FrigoMonitor) -> dict[str, Any]:
    incident = monitor.model.last_incident
    if not incident:
        return {}
    start, end = _incident(monitor, "start"), _incident(monitor, "end")
    return {
        "start": start,
        "duration_minutes": round((end - start).total_seconds() / 60),
        "peak": incident["peak"],
    }


SENSORS = (
    FrigoSensorDescription(
        key="status",
        device_class=SensorDeviceClass.ENUM,
        options=[status.value for status in Status],
        value=lambda monitor: monitor.model.status.value,
        attributes=_status_attributes,
    ),
    FrigoSensorDescription(
        key="trend",
        # Pas de classe « température » : un écart ne se convertit pas comme une température.
        native_unit_of_measurement="°C/h",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value=lambda monitor: monitor.model.trend,
    ),
    FrigoSensorDescription(
        key="time_over",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda monitor: monitor.minutes_over,
    ),
    FrigoSensorDescription(
        key="peak",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value=lambda monitor: monitor.model.peak,
    ),
    FrigoSensorDescription(
        key="time_to_danger",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value=lambda monitor: monitor.model.minutes_to_danger,
    ),
    FrigoSensorDescription(
        key="average",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value=lambda monitor: monitor.model.history.average,
        attributes=lambda monitor: {
            "minimum": monitor.model.history.low,
            "maximum": monitor.model.history.high,
        },
    ),
    FrigoSensorDescription(
        key="advice",
        device_class=SensorDeviceClass.ENUM,
        options=[advice.value for advice in Advice],
        value=lambda monitor: monitor.model.advice.value,
    ),
    FrigoSensorDescription(
        key="last_incident",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda monitor: _incident(monitor, "end"),
        attributes=_incident_attributes,
    ),
    FrigoSensorDescription(
        key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda monitor: monitor.humidity,
        exists=lambda monitor: monitor.humidity_sensor is not None,
    ),
    FrigoSensorDescription(
        key="door_openings",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value=lambda monitor: monitor.door_count,
        exists=lambda monitor: monitor.door is not None,
    ),
    FrigoSensorDescription(
        key="power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value=lambda monitor: monitor.power,
        exists=lambda monitor: monitor.power_sensor is not None,
    ),
    FrigoSensorDescription(
        key="daily_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        value=lambda monitor: monitor.daily_energy,
        exists=lambda monitor: monitor.daily_energy_sensor is not None,
        attributes=lambda monitor: {
            "threshold": monitor.daily_energy_min,
            "check_hour": monitor.daily_energy_check_hour,
            "yesterday": monitor.energy_tracker.yesterday,
        },
    ),
)


def _battery_description(
    key: str, battery: Battery, get: Callable[[FrigoMonitor], Battery | None]
) -> FrigoSensorDescription:
    """Pile en pourcentage, ou en trois niveaux quand le capteur ne sait pas mieux."""

    def value(monitor: FrigoMonitor) -> float | str | None:
        current = get(monitor)
        return current.value(monitor.hass) if current else None

    if battery.kind == "percent":
        return FrigoSensorDescription(
            key=key,
            device_class=SensorDeviceClass.BATTERY,
            native_unit_of_measurement=PERCENTAGE,
            state_class=SensorStateClass.MEASUREMENT,
            entity_category=EntityCategory.DIAGNOSTIC,
            value=value,
        )
    return FrigoSensorDescription(
        key=key,
        device_class=SensorDeviceClass.ENUM,
        options=list(LEVELS),
        entity_category=EntityCategory.DIAGNOSTIC,
        value=value,
    )


async def async_setup_entry(
    hass: HomeAssistant, entry: FrigoGuardConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Ajoute les capteurs."""
    monitor = entry.runtime_data
    descriptions = [item for item in SENSORS if item.exists(monitor)]
    if monitor.battery:
        descriptions.append(_battery_description("battery", monitor.battery, lambda m: m.battery))
    if monitor.door_battery:
        descriptions.append(
            _battery_description("door_battery", monitor.door_battery, lambda m: m.door_battery)
        )
    async_add_entities(FrigoSensor(monitor, description) for description in descriptions)


class FrigoSensor(FrigoGuardEntity, SensorEntity):
    """Un capteur calculé."""

    entity_description: FrigoSensorDescription
    _unrecorded_attributes = frozenset({"history"})

    def __init__(self, monitor: FrigoMonitor, description: FrigoSensorDescription) -> None:
        super().__init__(monitor, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Valeur actuelle."""
        return self.entity_description.value(self.monitor)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Détails, pour les capteurs qui en ont."""
        attributes = self.entity_description.attributes
        return attributes(self.monitor) if attributes else None
