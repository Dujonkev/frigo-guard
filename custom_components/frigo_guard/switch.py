"""Interrupteur « Pause » de Frigo Guard."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import FrigoGuardConfigEntry
from .entity import FrigoGuardEntity
from .monitor import FrigoMonitor


async def async_setup_entry(
    hass: HomeAssistant, entry: FrigoGuardConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Ajoute l'interrupteur."""
    async_add_entities([PauseSwitch(entry.runtime_data)])


class PauseSwitch(FrigoGuardEntity, SwitchEntity):
    """Fait taire les alertes le temps de cuisiner, puis s'éteint tout seul."""

    def __init__(self, monitor: FrigoMonitor) -> None:
        super().__init__(monitor, "pause")

    @property
    def is_on(self) -> bool:
        """Pause en cours."""
        return self.monitor.model.paused_until is not None

    @property
    def extra_state_attributes(self) -> dict[str, datetime | None]:
        """Fin prévue."""
        return {"until": self.monitor.model.paused_until}

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Commence la pause, ou la prolonge."""
        self.monitor.set_pause(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Remet les alertes."""
        self.monitor.set_pause(False)
