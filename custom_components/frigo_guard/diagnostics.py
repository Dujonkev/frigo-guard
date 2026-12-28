"""Diagnostics Frigo Guard."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import FrigoGuardConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: FrigoGuardConfigEntry
) -> dict[str, Any]:
    """Réglages et état du calcul."""
    monitor = entry.runtime_data
    model = monitor.model
    return {
        "options": dict(entry.options),
        "status": model.status.value,
        "temperature": model.temperature,
        "trend": model.trend,
        "last_report": monitor.last_report.isoformat() if monitor.last_report else None,
        "episode": model.dump(),
        "humidity_sensor": monitor.humidity_sensor,
        "power_sensor": monitor.power_sensor,
        "daily_energy_sensor": monitor.daily_energy_sensor,
        "power": monitor.power,
        "daily_energy": monitor.daily_energy,
        "daily_energy_tracker": monitor.energy_tracker.dump()
        if monitor.daily_energy_sensor
        else None,
        "batteries": {name: battery.kind for name, battery in monitor.batteries.items()},
        "history": model.history.curve,
        "samples": [[when.isoformat(), value] for when, value in model.samples],
    }
