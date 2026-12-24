"""Trouve l'humidité et la pile des capteurs choisis, sans rien demander."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.const import PERCENTAGE, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

LEVELS = ("low", "medium", "high")


@dataclass(frozen=True, slots=True)
class Battery:
    """Pile d'un capteur : en pourcentage, par niveau, ou simple alerte."""

    entity_id: str
    kind: str  # percent, level ou alert

    def value(self, hass: HomeAssistant) -> float | str | None:
        """Pourcentage ou niveau ; None si on ne sait pas."""
        state = hass.states.get(self.entity_id)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        if self.kind == "alert":
            return "low" if state.state == STATE_ON else "high"
        if self.kind == "level":
            return state.state if state.state in LEVELS else None
        try:
            return float(state.state)
        except ValueError:
            return None

    def is_low(self, hass: HomeAssistant, minimum: float) -> bool | None:
        """Vrai si la pile est à changer."""
        value = self.value(hass)
        if value is None:
            return None
        return value == "low" if isinstance(value, str) else value <= minimum


def _device_class(entry: er.RegistryEntry) -> str | None:
    return entry.device_class or entry.original_device_class


def _battery_kind(entry: er.RegistryEntry) -> str | None:
    if entry.domain == "binary_sensor":
        return "alert" if _device_class(entry) == "battery" else None
    if entry.domain != "sensor":
        return None
    if _device_class(entry) == "battery":
        return "percent"
    # Certains capteurs Tuya donnent « low », « medium » ou « high ».
    return "level" if "battery_state" in entry.unique_id else None


@callback
def _siblings(hass: HomeAssistant, entity_id: str) -> list[er.RegistryEntry]:
    """Entités actives du même appareil, celles de la même intégration d'abord."""
    registry = er.async_get(hass)
    source = registry.async_get(entity_id)
    if source is None or source.device_id is None:
        return []
    return sorted(
        er.async_entries_for_device(registry, source.device_id),
        key=lambda entry: (entry.platform != source.platform, entry.entity_id),
    )


@callback
def find_humidity(hass: HomeAssistant, entity_id: str) -> str | None:
    """Capteur d'humidité du même appareil."""
    for entry in _siblings(hass, entity_id):
        if entry.domain == "sensor" and _device_class(entry) == "humidity":
            return entry.entity_id
    return None


@callback
def find_battery(hass: HomeAssistant, entity_id: str) -> Battery | None:
    """Pile du même appareil : un pourcentage de préférence, sinon un niveau ou une alerte."""
    found: dict[str, Battery] = {}
    for entry in _siblings(hass, entity_id):
        if (kind := _battery_kind(entry)) and kind not in found:
            found[kind] = Battery(entry.entity_id, kind)
    return found.get("percent") or found.get("level") or found.get("alert")


@callback
def chosen_battery(hass: HomeAssistant, entity_id: str) -> Battery:
    """Pile choisie à la main dans les réglages."""
    entry = er.async_get(hass).async_get(entity_id)
    if entry and (kind := _battery_kind(entry)):
        return Battery(entity_id, kind)
    state = hass.states.get(entity_id)
    percent = state is not None and state.attributes.get("unit_of_measurement") == PERCENTAGE
    return Battery(entity_id, "percent" if percent else "level")
