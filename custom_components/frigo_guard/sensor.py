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
from homeassistant.const import UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import FrigoGuardConfigEntry
from .entity import FrigoGuardEntity
from .model import Status
from .monitor import FrigoMonitor


@dataclass(frozen=True, kw_only=True)
class FrigoSensorDescription(SensorEntityDescription):
    """Capteur et façon de lire sa valeur."""

    value: Callable[[FrigoMonitor], Any]


SENSORS = (
    FrigoSensorDescription(
        key="status",
        device_class=SensorDeviceClass.ENUM,
        options=[status.value for status in Status],
        value=lambda monitor: monitor.model.status.value,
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
)


async def async_setup_entry(
    hass: HomeAssistant, entry: FrigoGuardConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Ajoute les capteurs."""
    async_add_entities(FrigoSensor(entry.runtime_data, description) for description in SENSORS)


class FrigoSensor(FrigoGuardEntity, SensorEntity):
    """Un capteur calculé."""

    entity_description: FrigoSensorDescription

    def __init__(self, monitor: FrigoMonitor, description: FrigoSensorDescription) -> None:
        super().__init__(monitor, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        """Valeur actuelle."""
        return self.entity_description.value(self.monitor)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Détails, sur le capteur d'état seulement."""
        if self.entity_description.key != "status":
            return None
        model = self.monitor.model
        return {
            "temperature": model.temperature,
            "over_since": model.over_since,
            "danger_since": model.danger_since,
            "warn_temperature": model.settings.warn,
            "danger_temperature": model.settings.danger,
            "source": self.monitor.sensor,
        }
