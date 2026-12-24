"""Frigo Guard : surveille le froid d'un frigo ou d'un congélateur."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, PLATFORMS
from .frontend import async_register_card
from .monitor import FrigoMonitor, store_for

type FrigoGuardConfigEntry = ConfigEntry[FrigoMonitor]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Déclare la carte une seule fois."""
    await async_register_card(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FrigoGuardConfigEntry) -> bool:
    """Démarre la surveillance d'un appareil."""
    monitor = FrigoMonitor(hass, entry)
    await monitor.async_start()
    entry.runtime_data = monitor
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _remove_stale_entities(hass, entry)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


def _remove_stale_entities(hass: HomeAssistant, entry: FrigoGuardConfigEntry) -> None:
    """Retire les entités d'un capteur qui n'est plus utilisé (porte, pile, humidité)."""
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.unique_id not in entry.runtime_data.unique_ids:
            registry.async_remove(entity.entity_id)


async def _async_reload(hass: HomeAssistant, entry: FrigoGuardConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: FrigoGuardConfigEntry) -> bool:
    """Arrête la surveillance."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: FrigoGuardConfigEntry) -> None:
    """Efface l'épisode enregistré."""
    await store_for(hass, entry.entry_id).async_remove()
