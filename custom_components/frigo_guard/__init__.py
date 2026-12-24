"""Frigo Guard : surveille le froid d'un frigo ou d'un congélateur."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import PLATFORMS
from .monitor import FrigoMonitor, store_for

type FrigoGuardConfigEntry = ConfigEntry[FrigoMonitor]


async def async_setup_entry(hass: HomeAssistant, entry: FrigoGuardConfigEntry) -> bool:
    """Démarre la surveillance d'un appareil."""
    monitor = FrigoMonitor(hass, entry)
    await monitor.async_start()
    entry.runtime_data = monitor
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: FrigoGuardConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: FrigoGuardConfigEntry) -> bool:
    """Arrête la surveillance."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: FrigoGuardConfigEntry) -> None:
    """Efface l'épisode enregistré."""
    await store_for(hass, entry.entry_id).async_remove()
