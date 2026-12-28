"""Alertes Frigo Guard."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import FrigoGuardConfigEntry
from .const import KIND_FRIDGE
from .entity import FrigoGuardEntity
from .model import Status
from .monitor import FrigoMonitor


async def async_setup_entry(
    hass: HomeAssistant, entry: FrigoGuardConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Ajoute les alertes."""
    monitor = entry.runtime_data
    entities: list[FrigoGuardEntity] = [TooWarm(monitor), SensorSilent(monitor)]
    if monitor.door:
        entities.append(DoorLeftOpen(monitor))
    if monitor.kind == KIND_FRIDGE:
        entities.append(FreezeRisk(monitor))
    if monitor.humidity_sensor:
        entities.append(HumidityHigh(monitor))
    if monitor.batteries:
        entities.append(BatteryLow(monitor))
    if monitor.daily_energy_sensor:
        entities.append(LowDailyEnergy(monitor))
    async_add_entities(entities)


class TooWarm(FrigoGuardEntity, BinarySensorEntity):
    """Allumée quand l'appareil est trop chaud."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, monitor: FrigoMonitor) -> None:
        super().__init__(monitor, "too_warm")

    @property
    def is_on(self) -> bool | None:
        """Inconnue tant que le capteur ne donne rien."""
        status = self.monitor.model.status
        if status is Status.NO_DATA:
            return None
        return status in (Status.WARM, Status.CRITICAL)


class SensorSilent(FrigoGuardEntity, BinarySensorEntity):
    """Allumée quand le capteur de température ne répond plus."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, monitor: FrigoMonitor) -> None:
        super().__init__(monitor, "sensor_silent")

    @property
    def is_on(self) -> bool:
        """État du capteur source."""
        return self.monitor.model.status is Status.NO_DATA


class DoorLeftOpen(FrigoGuardEntity, BinarySensorEntity):
    """Allumée quand la porte est restée ouverte."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, monitor: FrigoMonitor) -> None:
        super().__init__(monitor, "door_left_open")

    @property
    def is_on(self) -> bool | None:
        """Porte ouverte depuis trop longtemps."""
        return self.monitor.door_left_open


class FreezeRisk(FrigoGuardEntity, BinarySensorEntity):
    """Allumée quand le frigo reste à 0 °C ou moins."""

    _attr_device_class = BinarySensorDeviceClass.COLD

    def __init__(self, monitor: FrigoMonitor) -> None:
        super().__init__(monitor, "freeze_risk")

    @property
    def is_on(self) -> bool | None:
        """Les aliments risquent de geler."""
        return self.monitor.freeze_risk


class HumidityHigh(FrigoGuardEntity, BinarySensorEntity):
    """Allumée quand l'humidité reste haute : joint abîmé, plat chaud, condensation."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, monitor: FrigoMonitor) -> None:
        super().__init__(monitor, "humidity_high")

    @property
    def is_on(self) -> bool | None:
        """Au-dessus de la limite depuis une heure."""
        return self.monitor.humidity_high


class BatteryLow(FrigoGuardEntity, BinarySensorEntity):
    """Allumée dès que la pile d'un des capteurs est faible."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, monitor: FrigoMonitor) -> None:
        super().__init__(monitor, "battery_low")

    @property
    def is_on(self) -> bool | None:
        """Pile à changer."""
        return self.monitor.battery_low

    @property
    def extra_state_attributes(self) -> dict[str, float | str | None]:
        """Valeur de chaque pile."""
        hass = self.monitor.hass
        return {name: battery.value(hass) for name, battery in self.monitor.batteries.items()}


class LowDailyEnergy(FrigoGuardEntity, BinarySensorEntity):
    """Allumée quand la consommation du jour est anormalement basse."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, monitor: FrigoMonitor) -> None:
        super().__init__(monitor, "low_daily_energy")

    @property
    def is_on(self) -> bool | None:
        """Consommation sous le seuil après l'heure de vérification."""
        return self.monitor.energy_low

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Détails de la vérification journalière."""
        return {
            "daily_energy": self.monitor.daily_energy,
            "threshold": self.monitor.daily_energy_min,
            "check_hour": self.monitor.daily_energy_check_hour,
            "yesterday": self.monitor.energy_tracker.yesterday,
        }
