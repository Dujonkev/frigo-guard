"""Base commune des entités Frigo Guard."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import CONF_KIND, DOMAIN
from .monitor import FrigoMonitor


class FrigoGuardEntity(Entity):
    """Entité mise à jour par la surveillance."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, monitor: FrigoMonitor, key: str) -> None:
        self.monitor = monitor
        entry = monitor.entry
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        monitor.unique_ids.add(self._attr_unique_id)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Frigo Guard",
            model="Congélateur" if entry.options[CONF_KIND] == "freezer" else "Réfrigérateur",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        """S'abonne à la surveillance."""
        self.async_on_remove(self.monitor.async_listen(self.async_write_ha_state))
