"""Alertes Frigo Guard."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import FrigoGuardConfigEntry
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
